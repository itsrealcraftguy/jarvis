"""PC-Sprachclient v2: Stufe A (openWakeWord) + Stufe B + Befehls-STT lokal auf der GPU, nur Text zum Server, Antwort-Audio gestreamt."""
import asyncio, collections, json, os, re, shutil, subprocess, time, unicodedata, wave
import numpy as np, openwakeword, websockets
from faster_whisper import WhisperModel
from openwakeword.model import Model
from rapidfuzz import fuzz
CFG = dict(server=os.environ.get("JARVIS_WS", "ws://jarvis.local:8080/ws/voice"), token=os.environ.get("JARVIS_TOKEN", ""),
           thr_a=float(os.environ.get("THR_A", 0.55)), n_a=int(os.environ.get("N_A", 2)), dev=os.environ.get("WHISPER_DEVICE", "cuda"),
           mic=os.environ.get("JARVIS_MIC", "alsa_input.usb-Logitech_G_series_G435_Wireless_Gaming_Headset_202105190004-00.mono-fallback"))
CHUNK = 1280; FR_S = CHUNK / 16000
CALL_APPS = re.compile(r"discord|vesktop|zoom|teams|webrtc|signal|telegram|skype|meet", re.I)
SNIP = os.path.expanduser("~/jarvis-pc/snippets"); os.makedirs(SNIP, exist_ok=True)
PROFILES = {"normal": dict(ratio=88, min_prob=0.45, max_nospeech=0.35), "strict": dict(ratio=93, min_prob=0.60, max_nospeech=0.25)}
HEY = {"hey", "hei", "he", "hay", "hej", "ey", "hi", "heh"}
def log(*a): print(*a, flush=True)
STATE_F = os.path.expanduser("~/jarvis-pc/state.json")
def sload():
    try: return json.load(open(STATE_F))
    except Exception: return {}
def ssave(d): json.dump(d, open(STATE_F, "w"))
LAST = {"snip": None}
NEG = os.path.expanduser("~/jarvis-pc/negatives"); os.makedirs(NEG, exist_ok=True)
def mark_false() -> str:
    """'falsch ausgeloest': letzten Schnipsel als Negativ sichern, Stufe A strenger (+0.04, max +0.25), Sprecher-Schwelle +0.02."""
    st = sload(); st["thr_adj"] = min(0.25, st.get("thr_adj", 0.0) + 0.04); st["spk_adj"] = min(0.2, st.get("spk_adj", 0.0) + 0.02); ssave(st)
    if LAST["snip"] and os.path.exists(LAST["snip"]): shutil.copy(LAST["snip"], NEG)
    log(f"falsch ausgeloest markiert: thr_adj={st['thr_adj']:.2f}"); return "ok"

# ---------------- Whisper (GPU) ----------------
_wb = _wc = None
def load_whisper(name):
    from huggingface_hub.errors import LocalEntryNotFoundError
    config = {"device": CFG["dev"], "compute_type": "float16" if CFG["dev"] == "cuda" else "int8"}
    try:
        return WhisperModel(name, local_files_only=True, **config)
    except LocalEntryNotFoundError:
        return WhisperModel(name, **config)

def whisper_b():
    global _wb
    if _wb is None: _wb = load_whisper("small")
    return _wb
def whisper_c():
    global _wc
    if _wc is None: _wc = load_whisper("large-v3-turbo")
    return _wc
def f32(pcm: bytes): return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
def norm(s):
    s = unicodedata.normalize("NFKD", s.lower()); s = "".join(c for c in s if not unicodedata.combining(c)); return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())
def stage_b(pcm: bytes, profile: str):
    """-> (ok, text, wake_end_s, reason)"""
    P = PROFILES[profile]
    segs, _ = whisper_b().transcribe(f32(pcm), language="de", beam_size=1, vad_filter=True, condition_on_previous_text=False, word_timestamps=True, initial_prompt="Hey Jarvis.")
    segs = list(segs)
    if not segs: return False, "", 0, "keine Sprache"
    text = " ".join(s.text.strip() for s in segs); words = norm(text).split()
    n = 0
    if len(words) >= 2 and words[0] in HEY and fuzz.ratio(words[1], "jarvis") >= P["ratio"]: n = 2
    elif words and fuzz.ratio(words[0], "heyjarvis") >= P["ratio"]: n = 1
    elif words and fuzz.ratio(words[0], "jarvis") >= max(P["ratio"], 90): n = 1
    if not n: return False, text, 0, "Wake nicht am Anfang"
    ws = [w for s in segs for w in (s.words or [])]
    wp = sum(w.probability for w in ws[:n]) / max(1, len(ws[:n])) if ws else 0.0
    if wp < P["min_prob"]: return False, text, 0, f"wort-prob {wp:.2f}"
    if segs[0].no_speech_prob > P["max_nospeech"]: return False, text, 0, "no_speech"
    return True, text, (ws[n - 1].end if len(ws) >= n else 1.0), "ok"
def warmup():
    noise = (np.random.randn(32000) * 0.05).astype(np.float32)
    for m in (whisper_b(), whisper_c()):
        for _ in range(2): list(m.transcribe(noise, language="de", beam_size=1, vad_filter=False, word_timestamps=True)[0])
def stt_cmd(pcm: bytes) -> str:
    segs, _ = whisper_c().transcribe(f32(pcm), language="de", beam_size=2, vad_filter=True, condition_on_previous_text=False,
                                     initial_prompt="Jarvis, Chef, Minecraft, EduPage, Kalender, Termin, Timer, Desktop, Firefox, Spotify, Discord.")
    return " ".join(s.text.strip() for s in segs).strip()

# ---------------- Audio ----------------
def beep_file():
    p = os.path.expanduser("~/jarvis-pc/beep3.wav")
    if not os.path.exists(p):
        sr = 24000
        def tone(f, d): t = np.arange(int(sr * d)) / sr; return np.sin(2 * np.pi * f * t) * np.sin(np.pi * t / d) ** 2      # weich ein- und ausblenden
        sig = (np.concatenate([tone(523, .09), tone(784, .11)]) * 0.45 * 32767).astype(np.int16)                                # sanftes "Blopp" (C5 -> G5)
        with wave.open(p, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(sig.tobytes())
    return p
VOL = os.environ.get("JARVIS_VOL", "78000")       # 65536 = 100 %
BEEP_VOL = os.environ.get("JARVIS_BEEP_VOL", "60000")

def beep():
    # Keep PipeWire's saved volume for the short signal separate from spoken replies.
    subprocess.Popen(["paplay", "--client-name=Jarvis-Signal", "--stream-name=Jarvis-Signal",
                      "--property=application.id=org.jarvis.signal", f"--volume={BEEP_VOL}", beep_file()],
                     stderr=subprocess.DEVNULL)
FOLLOWUP_MAX = int(os.environ.get("JARVIS_FOLLOWUP", "3"))    # Nachfragen ohne Wakeword (0 = aus)
FOLLOWUP_WIN = float(os.environ.get("JARVIS_FOLLOWUP_WIN", "6"))
def call_app_active() -> bool:
    try: return bool(CALL_APPS.search(subprocess.run(["pactl", "list", "source-outputs"], capture_output=True, text=True, timeout=3).stdout))
    except Exception: return False
async def play_pcm(pcm: bytes, rate=24000):
    p = await asyncio.create_subprocess_exec("paplay", f"--volume={VOL}", "--raw", f"--rate={rate}", "--format=s16le", "--channels=1", stdin=asyncio.subprocess.PIPE); await p.communicate(pcm)
BANK = os.path.expanduser("~/jarvis-pc/bank_q")
async def qwen_speak(text: str) -> bool:
    """Lokaler Qwen-Dienst: Satz fuer Satz abspielen. False wenn Dienst nicht erreichbar."""
    try: r, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", 8765), 1.5)
    except Exception: return False
    p = await asyncio.create_subprocess_exec("paplay", f"--volume={VOL}", "--raw", "--rate=24000", "--format=s16le", "--channels=1", stdin=asyncio.subprocess.PIPE)
    try:
        w.write((json.dumps({"text": text}) + "\n").encode()); await w.drain()
        while True:
            n = int.from_bytes(await asyncio.wait_for(r.readexactly(4), 60), "little")
            if n == 0: break
            p.stdin.write(await r.readexactly(n)); await p.stdin.drain()
        return True
    except Exception: return False
    finally:
        try: p.stdin.close(); await p.wait(); w.close()
        except Exception: pass
async def speaker_score(pcm: bytes):
    """Kosinus-Aehnlichkeit zu dem Sprecherprofil (None = kein Profil/Dienst aus)."""
    try:
        r, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", 8766), 1.0)
        w.write(len(pcm).to_bytes(4, "little") + pcm); await w.drain()
        d = json.loads(await asyncio.wait_for(r.readline(), 3)); w.close(); return d.get("score")
    except Exception: return None
SPK_THR = {"normal": float(os.environ.get("SPK_THR", 0.30)), "strict": float(os.environ.get("SPK_THR_STRICT", 0.40))}
def save_snip(pcm: bytes, tag: str):
    d = os.path.join(SNIP, time.strftime("%Y-%m-%d")); os.makedirs(d, exist_ok=True); p = os.path.join(d, time.strftime("%H%M%S") + f"_{tag}.wav")
    with wave.open(p, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm[:16000 * 2 * 4])
    LAST["snip"] = p
    for dd in os.listdir(SNIP):
        fp = os.path.join(SNIP, dd)
        if os.path.isdir(fp) and time.time() - os.path.getmtime(fp) > 7 * 86400: shutil.rmtree(fp, ignore_errors=True)

class Mic:
    def __init__(self): self.q: asyncio.Queue = asyncio.Queue(maxsize=400); self.proc = None
    async def run(self):
        wavf = os.environ.get("JARVIS_WAV")
        if wavf:
            with wave.open(wavf) as w: data = w.readframes(w.getnframes())
            data = b"\x00" * 2 * 16000 * 12 + data + b"\x00" * 2 * 16000 * 30
            for i in range(0, len(data) - CHUNK * 2, CHUNK * 2):
                await self.q.put(np.frombuffer(data[i:i + CHUNK * 2], dtype=np.int16)); await asyncio.sleep(FR_S)   # Echtzeit
            return
        p = self.proc = await asyncio.create_subprocess_exec("parec", f"--device={CFG['mic']}", "--format=s16le", "--rate=16000", "--channels=1", "--latency-msec=30", stdout=asyncio.subprocess.PIPE)
        while True:
            b = await p.stdout.readexactly(CHUNK * 2)
            if self.q.full(): self.q.get_nowait()
            await self.q.put(np.frombuffer(b, dtype=np.int16))
    async def next(self): return await self.q.get()
    def stop(self):
        if self.proc and self.proc.returncode is None: self.proc.kill()
    def flush(self):
        while not self.q.empty(): self.q.get_nowait()
def rms(f): return float(np.sqrt(np.mean(f.astype(np.float32) ** 2)))

async def record_command(mic: Mic, pre=(), floor=250.0, start_window=4.5, end_silence=5):
    """Befehl aufnehmen: Start-Fenster 4.5 s, Ende nach 0.6 s Stille NACH mindestens 0.4 s echter Sprache, max 9 s.
    'pre' = Frames nach dem Wake-Wort (Rest vom Wake-Wort zaehlt nicht als Befehl)."""
    thr = max(floor * 2.5, 600); buf, silent, voiced, t0 = [], 0, 0, time.time()
    def take(f):
        nonlocal silent, voiced
        buf.append(f)
        if rms(f) > thr: voiced += 1; silent = 0
        else: silent += 1
    for f in pre: take(f)
    while True:
        if voiced >= 4 and silent >= end_silence: break
        if (voiced < 4 and time.time() - t0 > start_window) or time.time() - t0 > (9 if start_window < 10 else 30): break
        take(await mic.next())
    return np.concatenate(buf).tobytes() if voiced >= 4 else b""

PUNCT = [(r"\b(neuer absatz)\b", "\n\n"), (r"\b(neue zeile)\b", "\n"), (r"\s*\b(fragezeichen)\b", "?"), (r"\s*\b(ausrufezeichen)\b", "!"), (r"\s*\b(doppelpunkt)\b", ":"),
         (r"\s*\b(semikolon|strichpunkt)\b", ";"), (r"\s*\b(komma)\b", ","), (r"\s*\b(punkt)\b", "."), (r"\b(anführungszeichen)\b", '"')]
def dict_text(t: str) -> str:
    for pat, rep in PUNCT: t = re.sub(pat, rep, t, flags=re.I)
    return t.strip()
async def dictate(mic, floor):
    """Diktatmodus: jede Sprechpause -> Text ins aktive Fenster, bis 'Diktat Ende'."""
    import pc_agent
    log("Diktat an"); beep()
    while True:
        cmd = await record_command(mic, (), floor, start_window=60.0, end_silence=11)
        if not cmd: continue
        t = (await asyncio.to_thread(stt_cmd, cmd)).strip()
        if not t: continue
        if re.search(r"\b(diktat (ende|aus|beenden)|ende des diktats|fertig diktiert)\b", t.lower()): log("Diktat aus"); beep(); return
        txt = dict_text(t); log(f"diktat: {txt!r}"); await asyncio.to_thread(pc_agent.type_text, txt + " ")

PTT_KEY = int(os.environ.get("JARVIS_PTT_KEY", "54"))       # 54 = rechte Shift-Taste
PTT_HOLD = 0.35                                              # erst nach so langem Halten (allein) hoert Jarvis zu
async def review_command(text):
    if not text or not sload().get("review_speech", False):
        return text
    import sys
    from pc_agent import gui_env
    gui_env()
    script = os.path.join(os.path.dirname(__file__), "speech_review.py")
    process = None
    try:
        process = await asyncio.create_subprocess_exec(
            sys.executable, script, text, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL)
        result, _ = await asyncio.wait_for(process.communicate(), timeout=45)
        if process.returncode:
            log("Sprachtext-Prüfung konnte nicht geöffnet werden")
        return result.decode().strip()[:4000] if not process.returncode else ""
    except (OSError, TimeoutError):
        log("Sprachtext-Prüfung abgebrochen")
        return ""
    finally:
        if process is not None and process.returncode is None:
            process.kill()
            await process.wait()


async def ptt_loop(ws, evt, st):
    """Sprechtaste: Taste ALLEIN halten -> Mikro an (nur waehrend des Haltens), loslassen -> Jarvis antwortet. Andere Taste dazwischen = Abbruch (z. B. Grossschreiben)."""
    import evdev
    from evdev import ecodes
    devs = []
    for pth in evdev.list_devices():
        try:
            d = evdev.InputDevice(pth)
            if "ydotool" not in d.name and PTT_KEY in d.capabilities().get(ecodes.EV_KEY, []): devs.append(d)
        except Exception: pass
    log("Sprechtaste aktiv auf: " + ", ".join(sorted({d.name.strip() for d in devs})))
    q: asyncio.Queue = asyncio.Queue()
    async def pump(d):
        try:
            async for e in d.async_read_loop():
                if e.type == ecodes.EV_KEY and e.value in (0, 1): await q.put((e.code, e.value))
        except Exception as ex: log("Sprechtaste Geraet weg:", d.name, type(ex).__name__)
    pumps = [asyncio.create_task(pump(d)) for d in devs]
    rec = {"on": False, "cancel": False, "task": None}
    async def record():
        await asyncio.sleep(PTT_HOLD)
        if rec["cancel"]: return
        rec["on"] = True; rec["t0"] = time.time()
        if st.get("play") and st["play"].returncode is None:
            try: st["play"].kill()
            except Exception: pass
        mic = Mic(); mt = asyncio.create_task(mic.run()); buf = []; beep(); t0 = time.time()
        try:
            while rec["on"] and time.time() - t0 < 30:
                try: buf.append(await asyncio.wait_for(mic.next(), 0.2))
                except asyncio.TimeoutError: pass
        finally:
            mt.cancel()
            mic.stop()
            await asyncio.gather(mt, return_exceptions=True)
        if rec["cancel"]:
            log("Sprechtaste: abgebrochen")
            return
        samples = np.concatenate(buf) if buf else np.empty(0, dtype=np.int16)
        if not np.any(samples):
            log("Sprechtaste: Mikrofon liefert kein Signal")
            if not st["muted"]:
                await ws.send(json.dumps({"type": "tts_fallback", "text":
                    "Vom Mikrofon kommt kein Ton. Prüfe bitte die Stummschaltung am Headset."}))
            return
        pcm = samples.tobytes()
        if len(pcm) < 16000: log("Sprechtaste: zu kurz"); return
        beep(); t1 = time.time(); text = (await asyncio.to_thread(stt_cmd, pcm)).strip()
        log(f"Sprechtaste: {text!r} (Aufnahme {len(pcm)/32000:.1f}s, STT {time.time()-t1:.2f}s)")
        if not text:
            if not st["muted"]:
                await ws.send(json.dumps({"type": "tts_fallback", "text": "Ich habe nichts verstanden. Versuch es noch einmal."}))
            return
        text = await review_command(text)
        if not text: return
        evt["done"].clear(); await ws.send(json.dumps({"type": "text", "text": text}))
        try: await asyncio.wait_for(evt["done"].wait(), 90)
        except asyncio.TimeoutError: pass
    try:
        while True:
            code, val = await q.get()
            if code == PTT_KEY and val == 1:
                if rec["task"] and not rec["task"].done(): continue
                rec.update(on=False, cancel=False); rec["task"] = asyncio.create_task(record())
            elif code == PTT_KEY and val == 0:
                if rec["on"]: rec["on"] = False                    # loslassen -> auswerten
                else: rec["cancel"] = True                         # kurz getippt -> nichts
            elif val == 1 and rec["task"] and not rec["task"].done() and (not rec["on"] or time.time() - rec.get("t0", 0) < 1.0):
                rec["cancel"] = True; rec["on"] = False            # Shift + Buchstabe = Grossschreiben, kein Jarvis
    finally:
        for t in pumps: t.cancel()

async def main():
    WAKE = os.environ.get("JARVIS_WAKE", "1") != "0"          # 0 = kein Mikrofon/kein "Hey Jarvis", PC bleibt fernsteuerbar
    if WAKE:
        path = [x for x in openwakeword.get_pretrained_model_paths() if "hey_jarvis" in x]
        oww = Model(wakeword_model_paths=path, vad_threshold=0.5)
    log("lade Whisper ..."); await asyncio.to_thread(warmup); log("Whisper bereit")
    if WAKE: mic = Mic(); mtask = asyncio.create_task(mic.run())
    else: mic = None; mtask = asyncio.create_task(asyncio.sleep(0)); log("Wakeword AUS: nur Fernsteuerung, Mikrofon bleibt zu")
    ring = collections.deque(maxlen=int(1.6 / FR_S)); hits = 0; st = {"muted": False, "play": None}; strict = False; last = 0; last_log = 0; mx_lv = mx_sc = 0.0; last_pegel = time.time(); floor = 250.0
    async with websockets.connect(f"{CFG['server']}?device=pc", additional_headers={"Authorization": f"Bearer {CFG['token']}"}, max_size=2**24) as ws:
        log("verbunden")
        evt = {"claim": asyncio.Future(), "done": asyncio.Event()}
        async def listener():
            async for m in ws:
                if isinstance(m, bytes) and st.get("asr"):
                    req = st.pop("asr")
                    async def work(req=req, pcm=m):
                        if req["mode"] == "wake":
                            ok, text, wend, why = await asyncio.to_thread(stage_b, pcm, req.get("profile", "normal")); res = {"ok": ok, "text": text, "wend": wend, "reason": why}
                        elif req["mode"] == "spk": res = {"score": await speaker_score(pcm)}
                        else: res = {"text": await asyncio.to_thread(stt_cmd, pcm)}
                        await ws.send(json.dumps({"type": "asr_result", "id": req["id"], "result": res}))
                    asyncio.create_task(work()); continue
                if isinstance(m, bytes):
                    if st["play"] and st["play"].stdin: st["play"].stdin.write(m); continue
                    st["legacy"] = m; asyncio.create_task(play_pcm(m)); continue
                d = json.loads(m); t = d.get("type")
                if t == "mute": st["muted"] = d["value"]
                elif t == "claim":
                    if not evt["claim"].done(): evt["claim"].set_result(d["ok"])
                elif t == "asr": st["asr"] = d
                elif t == "tts_req":
                    async def serve(d=d):
                        try: r, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", 8765), 1.5)
                        except Exception: await ws.send(json.dumps({"type": "tts_end", "id": d["id"]})); return
                        try:
                            w.write((json.dumps({"text": d["text"]}) + "\n").encode()); await w.drain()
                            while True:
                                n = int.from_bytes(await asyncio.wait_for(r.readexactly(4), 60), "little")
                                if n == 0: break
                                pcm = await r.readexactly(n); await ws.send(json.dumps({"type": "tts_chunk", "id": d["id"]})); await ws.send(pcm)
                        except Exception: pass
                        finally:
                            w.close(); await ws.send(json.dumps({"type": "tts_end", "id": d["id"]}))
                    asyncio.create_task(serve())
                elif t == "say":
                    async def speak(d=d):
                        st["speaking"] = True
                        try:
                            ks = d.get("keys"); paths = [f"{BANK}/{k}.pcm" for k in ks] if ks else []
                            if paths and all(os.path.exists(x) for x in paths):
                                await play_pcm(b"".join(open(x, "rb").read() for x in paths)); evt["done"].set(); return
                            if await qwen_speak(d["text"]): evt["done"].set(); return
                            await ws.send(json.dumps({"type": "tts_fallback", "text": d["text"]}))      # Server spricht (Edge)
                        finally: st["speaking"] = False
                    asyncio.create_task(speak())
                elif t == "audio_start":
                    st["play"] = await asyncio.create_subprocess_exec("paplay", f"--volume={VOL}", "--raw", f"--rate={d.get('rate', 24000)}", "--format=s16le", "--channels=1", stdin=asyncio.subprocess.PIPE)
                elif t == "audio_end":
                    p = st["play"]; st["play"] = None
                    if p and p.stdin: p.stdin.close(); await p.wait()
                    evt["done"].set()
                elif t == "silent": evt["done"].set()
                elif t == "reply": log("antwort", d.get("text"))
                elif t == "pc" and d.get("action") == "dictation":
                    st["dict"] = bool(d["args"].get("on")); await ws.send(json.dumps({"type": "pc_result", "id": d["id"], "result": {"ok": True, "result": "ok"}}))
                elif t == "pc" and d.get("action") == "speech_review":
                    current = sload()
                    current["review_speech"] = bool(d["args"].get("on"))
                    ssave(current)
                    await ws.send(json.dumps({"type": "pc_result", "id": d["id"], "result": {"ok": True, "result": "ok"}}))
                elif t == "pc" and d.get("action") == "falsch":
                    await ws.send(json.dumps({"type": "pc_result", "id": d["id"], "result": {"ok": True, "result": mark_false()}}))
                elif t == "pc":
                    import pc_agent
                    res = await asyncio.to_thread(pc_agent.do, d["action"], d.get("args", {}))
                    await ws.send(json.dumps({"type": "pc_result", "id": d["id"], "result": res}))
        lt = asyncio.create_task(listener())
        if not WAKE:
            pt = asyncio.create_task(ptt_loop(ws, evt, st))
            try: await lt
            finally: lt.cancel(); pt.cancel()
            return
        try:
            while True:
                if lt.done(): break
                try: fr = await asyncio.wait_for(mic.next(), 5)
                except asyncio.TimeoutError: continue
                ring.append(fr); e = rms(fr)
                if time.time() - last > 2: strict, last = call_app_active(), time.time()
                if st.get("dict") and not st["play"] and not st.get("speaking"):
                    await dictate(mic, floor); st["dict"] = False; mic.flush(); oww.reset(); ring.clear(); continue
                if st["muted"] or st["play"] or st.get("speaking"): continue
                pr = oww.predict(fr); sc = max(pr.values()) if pr else 0.0
                mx_lv = max(mx_lv, e); mx_sc = max(mx_sc, sc)
                if e < floor * 2 + 60: floor = 0.99 * floor + 0.01 * e
                if time.time() - last_pegel > 10:
                    if mx_lv > 900: log(f"pegel max_rms={mx_lv:.0f} max_score={mx_sc:.2f} strict={strict}")
                    mx_lv = mx_sc = 0; last_pegel = time.time()
                thr, n = CFG["thr_a"] + sload().get("thr_adj", 0.0) + (0.1 if strict else 0), CFG["n_a"] + (2 if strict else 0)
                if sc >= 0.25 and time.time() - last_log > 1.0: log(f"stufeA score={sc:.2f} (Schwelle {thr:.2f} x{n})"); last_log = time.time()
                hits = hits + 1 if sc >= thr else 0
                if hits < n: continue
                hits = 0; t_trig = time.time()
                pre = list(ring); post = []
                for _ in range(3): post.append(await mic.next())                 # 0.25 s Nachlauf
                clip = np.concatenate(pre + post).tobytes()
                ok, text, wend, why = await asyncio.to_thread(stage_b, clip, "strict" if strict else "normal")
                save_snip(clip, "ok" if ok else "rej"); log(f"stufeB ok={ok} text={text!r} grund={why} ({time.time()-t_trig:.2f}s ab Trigger)")
                if ok:
                    sp = await speaker_score(clip); prof = "strict" if strict else "normal"
                    if sp is not None:
                        log(f"sprecher score={sp:.2f} (Schwelle {SPK_THR[prof]:.2f})")
                        if sp < SPK_THR[prof] + sload().get("spk_adj", 0.0): ok = False; log("abgelehnt: Stimme passt nicht zum Besitzer")
                if not ok: oww.reset(); ring.clear(); continue
                evt["claim"] = asyncio.get_running_loop().create_future(); await ws.send(json.dumps({"type": "claim"}))
                if not await asyncio.wait_for(evt["claim"], 3): oww.reset(); ring.clear(); continue      # andere Geraete haben Vorrang
                beep(); log(f"PIEP ({time.time()-t_trig:.2f}s ab Trigger)")
                frames = pre + post; k = int((max(0.0, wend) + 0.15) / FR_S); tail = frames[k:]
                cmd = await record_command(mic, tail, floor)
                if cmd:
                    save_snip(cmd, "cmd"); log(f"cmd-Audio {len(cmd)/32000:.2f}s, wake_end={wend:.2f}s, tail={len(tail)} Frames")
                    t1 = time.time(); text = await asyncio.to_thread(stt_cmd, cmd); log(f"befehl {text!r} (STT {time.time()-t1:.2f}s)")
                    rounds = 0
                    text = await review_command(text)
                    while text.strip():                                     # Gespraech: nach der Antwort ohne Wakeword nachfragen
                        evt["done"].clear(); await ws.send(json.dumps({"type": "text", "text": text}))
                        try: await asyncio.wait_for(evt["done"].wait(), 60)
                        except asyncio.TimeoutError: pass
                        rounds += 1
                        if rounds > FOLLOWUP_MAX or strict or st["muted"] or st.get("dict"): break
                        await asyncio.sleep(0.25); mic.flush(); beep()
                        nxt = await record_command(mic, (), floor, start_window=FOLLOWUP_WIN)
                        if not nxt: log("nachfrage: nichts gesagt"); break
                        sp = await speaker_score(nxt)
                        if sp is not None and sp < SPK_THR["normal"] - 0.05: log(f"nachfrage: andere Stimme ({sp:.2f})"); break
                        text = await asyncio.to_thread(stt_cmd, nxt); log(f"nachfrage {text!r}")
                        text = await review_command(text)
                        if re.fullmatch(r"(danke|danke schön|dankeschön|danke dir|nein|nö|ne|nee|passt|das wars|das war's|das war es|nichts|okay|ok|alles klar|gut)[ .!]*", text.lower().strip()): break
                mic.flush(); oww.reset(); ring.clear()
        finally: lt.cancel(); mtask.cancel(); mic.stop()

if __name__ == "__main__":
    while True:
        try: asyncio.run(main())
        except KeyboardInterrupt: break
        except Exception as ex: log("Verbindung verloren:", type(ex).__name__, str(ex)[:100])
        time.sleep(3)
