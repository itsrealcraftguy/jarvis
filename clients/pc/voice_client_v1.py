"""PC-Sprachclient: Mikro -> Stufe A (openWakeWord+VAD) -> Server (Stufe B) -> Befehl -> Antwort abspielen."""
import argparse, asyncio, json, os, re, subprocess, time, wave, collections
import numpy as np, websockets
from openwakeword.model import Model
CFG = dict(server=os.environ.get("JARVIS_WS", "ws://jarvis.local:8080/ws/voice"), token=os.environ.get("JARVIS_TOKEN", ""),
           thr_a=float(os.environ.get("THR_A", 0.55)), n_a=int(os.environ.get("N_A", 2)),
           mic=os.environ.get("JARVIS_MIC", "alsa_input.usb-Logitech_G_series_G435_Wireless_Gaming_Headset_202105190004-00.mono-fallback"))
CHUNK = 1280  # 80 ms @ 16 kHz
CALL_APPS = re.compile(r"discord|vesktop|zoom|teams|webrtc|signal|telegram|skype|meet", re.I)

def call_app_active() -> bool:
    try:
        o = subprocess.run(["pactl", "list", "source-outputs"], capture_output=True, text=True, timeout=3).stdout
        return bool(CALL_APPS.search(o))
    except Exception: return False

def chime(kind="on"):
    f = {"on": "/usr/share/sounds/freedesktop/stereo/message.oga", "off": "/usr/share/sounds/freedesktop/stereo/dialog-information.oga"}[kind]
    if os.path.exists(f): subprocess.Popen(["pw-play", "--volume", "0.4", f])

async def play_pcm(pcm: bytes, rate=24000):
    p = await asyncio.create_subprocess_exec("paplay", "--raw", f"--rate={rate}", "--format=s16le", "--channels=1", stdin=asyncio.subprocess.PIPE)
    await p.communicate(pcm)

class Mic:
    """Ein einziger Leser (parec oder WAV) -> Queue; 'drop' verwirft Frames waehrend Wiedergabe."""
    def __init__(self, wav=None): self.q: asyncio.Queue = asyncio.Queue(maxsize=400); self.wav = wav; self.proc = None
    def stop(self):
        if self.proc and self.proc.returncode is None: self.proc.kill()
    async def run(self):
        if self.wav:
            with wave.open(self.wav) as w: data = w.readframes(w.getnframes())
            data += b"\x00" * 2 * 16000 * 10
            for i in range(0, len(data) - CHUNK * 2, CHUNK * 2):
                await self.q.put(np.frombuffer(data[i:i + CHUNK * 2], dtype=np.int16))
            await self.q.put(None); return
        p = self.proc = await asyncio.create_subprocess_exec("parec", f"--device={CFG['mic']}", "--format=s16le", "--rate=16000", "--channels=1", "--latency-msec=40", stdout=asyncio.subprocess.PIPE)
        while True:
            b = await p.stdout.readexactly(CHUNK * 2)
            if self.q.full(): self.q.get_nowait()
            await self.q.put(np.frombuffer(b, dtype=np.int16))
    async def next(self): return await self.q.get()
    def flush(self):
        while not self.q.empty(): self.q.get_nowait()

def loud(f) -> bool: return float(np.sqrt(np.mean(f.astype(np.float32) ** 2))) > 600

async def record_command(mic: Mic, pre=()) -> bytes:
    """pre = Nachlauf-Frames nach dem Wakeword (Befehl im selben Atemzug)."""
    buf, silent, started, t0 = [], 0, False, time.time()
    for f in pre:
        if loud(f): started = True
        if started: buf.append(f)
    while True:
        f = await mic.next()
        if f is None: break
        e = float(np.sqrt(np.mean(f.astype(np.float32) ** 2)))
        if e > 450: started, silent = True, 0
        elif started: silent += 1
        if started: buf.append(f)
        if (started and silent > 10) or (not started and time.time() - t0 > 4) or time.time() - t0 > 8: break
    return np.concatenate(buf).tobytes() if buf else b""

async def main(a):
    import openwakeword
    path = [x for x in openwakeword.get_pretrained_model_paths() if "hey_jarvis" in x]
    oww = Model(wakeword_model_paths=path, vad_threshold=0.5)
    mic = Mic(a.wav); mtask = asyncio.create_task(mic.run())
    ring = collections.deque(maxlen=int(2.5 * 16000 / CHUNK)); hits = 0; st = {"muted": False}; strict = False; last = 0; last_log = 0; mx_lv = mx_sc = 0.0; last_pegel = time.time()
    async with websockets.connect(f"{CFG['server']}?device=pc", additional_headers={"Authorization": f"Bearer {CFG['token']}"}, max_size=2**24) as ws:
        print("verbunden", flush=True)
        replies: asyncio.Queue = asyncio.Queue()
        async def listener():
            async for m in ws:
                if isinstance(m, str):
                    d = json.loads(m)
                    if d.get("type") == "mute": st["muted"] = d["value"]
                    elif d.get("type") == "play": st["push"] = True
                    elif d.get("type") == "pc":
                        import pc_agent
                        res = await asyncio.to_thread(pc_agent.do, d["action"], d.get("args", {}))
                        await ws.send(json.dumps({"type": "pc_result", "id": d["id"], "result": res}))
                    else: await replies.put(d)
                elif st.pop("push", False): st["playing"] = True; await play_pcm(m); st["playing"] = False
                else: await replies.put(m)
        lt = asyncio.create_task(listener())
        while True:
            if lt.done(): break                                  # Verbindung weg -> neu verbinden
            try: fr = await asyncio.wait_for(mic.next(), 5)
            except asyncio.TimeoutError: continue
            if fr is None: await asyncio.sleep(1); break
            ring.append(fr)
            if not a.wav and time.time() - last > 2: strict, last = call_app_active(), time.time()
            if st["muted"] or st.get("playing"): continue
            pr = oww.predict(fr); sc = max(pr.values()) if pr else 0.0
            thr, n = CFG["thr_a"] + (0.1 if strict else 0), CFG["n_a"] + (2 if strict else 0)
            lv = float(np.sqrt(np.mean(fr.astype(np.float32) ** 2))); mx_lv = max(mx_lv, lv); mx_sc = max(mx_sc, sc)
            if time.time() - last_pegel > 10:
                if mx_lv > 900: print(f"pegel max_rms={mx_lv:.0f} max_score={mx_sc:.2f} strict={strict}", flush=True)
                mx_lv = mx_sc = 0; last_pegel = time.time()
            if sc >= 0.25 and time.time() - last_log > 1.0: print(f"stufeA score={sc:.2f} (Schwelle {thr:.2f} x{n})", flush=True); last_log = time.time()
            hits = hits + 1 if sc >= thr else 0
            if hits < n: continue
            hits = 0
            post = []
            pre = list(ring); utter = []; heard = False; sil = 0; t_u = time.time()      # bis Stille mitschneiden (Befehl im Atemzug moeglich)
            while True:
                f2 = await mic.next()
                if f2 is None: break
                utter.append(f2)
                if loud(f2): heard, sil = True, 0
                elif heard: sil += 1
                if (heard and sil > 9 and len(utter) > 12) or time.time() - t_u > 6.5: break
            await ws.send(json.dumps({"type": "wake", "scoreA": float(sc), "strict": strict})); await ws.send(np.concatenate(pre + utter).tobytes())
            res = await replies.get(); print("stufeB", res, flush=True)
            if res.get("ok") and res.get("inline"):
                while True:                                              # Antwort direkt abwarten
                    d = await replies.get()
                    if isinstance(d, bytes): await play_pcm(d); break
                    print("antwort", d, flush=True)
                    if d.get("type") == "silent": break
            elif res.get("ok"):
                if not res.get("ack"): chime("on")
                await asyncio.sleep(0.25)
                while st.get("playing") or st.get("push"): await asyncio.sleep(0.05)
                mic.flush()
                cmd = await record_command(mic)
                if cmd:
                    await ws.send(json.dumps({"type": "command"})); await ws.send(cmd)
                    while True:
                        d = await replies.get()
                        if isinstance(d, bytes): await play_pcm(d); break
                        print("antwort", d, flush=True)
                        if d.get("type") == "silent": chime("off"); break
                else: chime("off")
            mic.flush(); oww.reset(); ring.clear()
        lt.cancel(); mtask.cancel(); mic.stop()

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--wav"); args = ap.parse_args()
    while True:
        try: asyncio.run(main(args))
        except KeyboardInterrupt: break
        except Exception as ex: print("Verbindung verloren:", type(ex).__name__, flush=True)
        if args.wav: break
        time.sleep(3)
