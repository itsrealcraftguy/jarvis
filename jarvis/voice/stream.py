"""Serverseitige Sprach-Session fuer duenne Clients (Echo): Audio-Stream -> Stufe A -> Stufe B -> Befehl -> Antwort."""
import asyncio, collections, logging, time, wave, tempfile, os
import numpy as np, openwakeword
from openwakeword.model import Model
from jarvis.voice import wakecheck, stt, snippets
from jarvis.core import state
log = logging.getLogger("jarvis.stream")
CH = 1280
def _model():
    p = [x for x in openwakeword.get_pretrained_model_paths() if "hey_jarvis" in x]
    return Model(wakeword_model_paths=p, vad_threshold=0.5)

class Session:
    def __init__(self, name, send_json, send_bytes, handler, thr_a=0.75, n_a=3, remote=None):
        self.name, self.sj, self.sb, self.handler, self.remote = name, send_json, send_bytes, handler, remote
        self.oww = _model(); self.ring = collections.deque(maxlen=int(1.6 * 16000 / CH)); self.hits = 0
        self.mode = "idle"; self.buf = []; self.t0 = 0; self.started = False; self.silent = 0; self.post = []; self.thr, self.n = thr_a, n_a
        self.busy_until = 0; self.floor = 200.0; self.strict = False

    async def feed(self, b: bytes):
        fr = np.frombuffer(b, dtype=np.int16)
        self._n = getattr(self, "_n", 0) + 1; self._mx = max(getattr(self, "_mx", 0), float(np.sqrt(np.mean(fr.astype(np.float32) ** 2))) if len(fr) else 0)
        if self._n % 125 == 0:
            log.info("%s Mikro-Pegel (max RMS 10s): %d  mode=%s", self.name, self._mx, self.mode); self._mx = 0
        if len(fr) != CH or time.time() < self.busy_until or state.muted(): self.ring.append(fr) if len(fr) == CH else None; return
        self.ring.append(fr)
        if self.mode == "idle":
            e0 = float(np.sqrt(np.mean(fr.astype(np.float32) ** 2)))
            if e0 < self.floor * 2.0 + 60: self.floor = 0.98 * self.floor + 0.02 * e0     # Rauschpegel mitfuehren
            pr = await asyncio.to_thread(self.oww.predict, fr); sc = max(pr.values()) if pr else 0.0
            self.hits = self.hits + 1 if sc >= self.thr + (0.1 if self.strict else 0) else 0
            if self.hits >= self.n + (2 if self.strict else 0):
                self.hits = 0; self.mode = "post"; self.post = []; self.pre = list(self.ring); self.peak = sc; self.heard_post = False; self.sil_post = 0
        elif self.mode == "post":
            self.post.append(fr); e = float(np.sqrt(np.mean(fr.astype(np.float32) ** 2)))
            if e > max(self.floor * 2.8, 350): self.heard_post, self.sil_post = True, 0
            elif self.heard_post: self.sil_post += 1
            n_fr = len(self.post)
            if (self.heard_post and self.sil_post > 9 and n_fr > 12) or n_fr > int(6.5 * 16000 / CH):
                self.mode = "check"; clip = np.concatenate(list(self.pre) + self.post).tobytes()
                asyncio.create_task(self._stage_b(clip))
        elif self.mode == "cmd":
            e = float(np.sqrt(np.mean(fr.astype(np.float32) ** 2)))
            thr = max(self.floor * 2.8, 350)
            if e > thr: self.started, self.silent = True, 0
            elif self.started: self.silent += 1
            if self.started: self.buf.append(fr)
            now = time.time()
            if (self.started and self.silent > 10) or (not self.started and now - self.t0 > 4.5) or now - self.t0 > 9:
                self.mode = "busy"; asyncio.create_task(self._command())

    async def _stage_b(self, clip: bytes):
        snip = snippets.save(clip, {"device": self.name, "scoreA": float(self.peak)})
        res = None
        if self.remote:
            r = await self.remote("wake", clip, "strict" if self.strict else "normal")
            if r: res = wakecheck.Result(r["ok"], r.get("text", ""), "", r.get("reason", ""), 0.0, r.get("wend", -1.0) + 0.0 if r["ok"] else -1.0); self._remote = True
        if res is None: res = await asyncio.to_thread(wakecheck.check, snip, "strict" if self.strict else "normal")
        log.info("%s wake ok=%s text=%r reason=%s", self.name, res.ok, res.text, res.reason)
        state.put("last_snippet", snip)
        if not res.ok: self.mode = "idle"; self.oww.reset(); return
        if res.rest_t >= 0:
            pcm_rest = clip[max(0, int((res.rest_t - 0.15) * 16000)) * 2:]
            r2 = await self.remote("cmd", pcm_rest) if (self.remote and len(pcm_rest) > 16000 * 2 * 0.4) else None
            if r2 and r2.get("text"): res.rest = r2["text"]
            elif len(pcm_rest) > 16000 * 2 * 0.4:
                pr_ = tempfile.mktemp(suffix=".wav")
                with wave.open(pr_, "wb") as w_: w_.setnchannels(1); w_.setsampwidth(2); w_.setframerate(16000); w_.writeframes(pcm_rest)
                res.rest = (await asyncio.to_thread(stt.transcribe, pr_)) or res.rest; os.remove(pr_)
        if len(res.rest.split()) >= 2:                      # Befehl im selben Atemzug
            self.mode = "busy"; await self.sj({"type": "wake_inline"})
            try: await self.handler(res.rest)
            finally: self.mode = "idle"; self.oww.reset(); self.ring.clear(); self.busy_until = time.time() + 1.0
            return
        await self.sj({"type": "wake_ok"})
        self.buf = [np.frombuffer(f, dtype=np.int16) for f in [x.tobytes() for x in self.post[3:]] if float(np.sqrt(np.mean(np.frombuffer(f, dtype=np.int16).astype(np.float32) ** 2))) > 450][:0]
        self.started = False; self.silent = 0; self.mode = "cmd"; self.t0 = max(time.time(), self.busy_until)

    async def _command(self):
        try:
            if self.buf:
                pcm = np.concatenate(self.buf).tobytes(); r3 = await self.remote("cmd", pcm) if self.remote else None
                if r3 is not None and r3.get("text") is not None: text = r3["text"]
                else:
                    p = tempfile.mktemp(suffix=".wav")
                    with wave.open(p, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm)
                    text = await asyncio.to_thread(stt.transcribe, p); os.remove(p)
                log.info("%s befehl %r", self.name, text)
                if len(text.split()) >= 2 or text.strip():
                    await self.handler(text)
                else: await self.sj({"type": "silent"})
            else: await self.sj({"type": "silent"})
        finally:
            self.mode = "idle"; self.oww.reset(); self.ring.clear(); self.busy_until = time.time() + 1.0
