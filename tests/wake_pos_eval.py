"""W3 Positivtest (PC): eigene 'Hey Jarvis'-Aufnahmen (enroll/pos) durch Stufe A + Stufe B (+ Sprecherpruefung). Ziel >= 95 %.
Aufruf: python wake_pos_eval.py [ordner]"""
import asyncio, glob, os, sys, wave, numpy as np, openwakeword
from openwakeword.model import Model
sys.path.insert(0, os.path.expanduser("~/jarvis-pc/app"))
import voice_client as vc
CH = 1280
async def main(folder):
    path = [x for x in openwakeword.get_pretrained_model_paths() if "hey_jarvis" in x]
    files = sorted(glob.glob(folder + "/*.wav")); res = {"normal": [0, 0, 0], "strict": [0, 0, 0]}; rows = []
    for f in files:
        w = wave.open(f); a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16); w.close()
        a = np.concatenate([np.zeros(16000, dtype=np.int16), a, np.zeros(16000, dtype=np.int16)])
        m = Model(wakeword_model_paths=path, vad_threshold=0.5); sc = np.array([max(m.predict(a[i * CH:(i + 1) * CH]).values() or [0]) for i in range(len(a) // CH)])
        for p, (thr, n) in {"normal": (0.55, 2), "strict": (0.65, 4)}.items():
            hits = 0; trig = None
            for i, s in enumerate(sc):
                hits = hits + 1 if s >= thr else 0
                if hits >= n: trig = i; break
            res[p][0] += 1
            if trig is None: rows.append((os.path.basename(f), p, "StufeA verpasst", round(float(sc.max()), 2))); continue
            clip = a[max(0, (trig - 19) * CH):(trig + 4) * CH].tobytes(); ok, text, _, why = vc.stage_b(clip, p)
            if ok:
                sp = await vc.speaker_score(clip)
                if sp is None or sp >= vc.SPK_THR[p]: res[p][1] += 1
                else: rows.append((os.path.basename(f), p, f"Sprecher {sp:.2f}", 0))
            else: rows.append((os.path.basename(f), p, f"StufeB: {why} {text!r}", 0))
    for p in res: print(f"{p}: {res[p][1]}/{res[p][0]} erkannt = {100*res[p][1]/max(1,res[p][0]):.1f} %")
    for r in rows[:25]: print("  verpasst:", r)
asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/jarvis-pc/enroll/pos")))
