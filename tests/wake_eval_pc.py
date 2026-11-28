"""Offline-Negativtest W1 (PC, GPU): Korpus-Audio durch Stufe A (normal+streng) -> Stufe B. Ziel: 0 Aktivierungen.
Aufruf: python wake_eval_pc.py <ordner_mit_wavs> [max_stunden]"""
import glob, os, sys, time, wave, numpy as np, openwakeword
from openwakeword.model import Model
sys.path.insert(0, os.path.expanduser("~/jarvis-pc/app"))
import voice_client as vc
CH = 1280
def run(folder, max_h):
    path = [x for x in openwakeword.get_pretrained_model_paths() if "hey_jarvis" in x]
    prof = {"normal": (0.55, 2), "strict": (0.65, 4)}
    stats = {p: dict(trig=0, act=0, hits=[]) for p in prof}; total_s = 0.0; t0 = time.time()
    for f in sorted(glob.glob(folder + "/*.wav")):
        if total_s / 3600 >= max_h: break
        w = wave.open(f); a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16); w.close(); total_s += len(a) / 16000
        m = Model(wakeword_model_paths=path, vad_threshold=0.5); n = len(a) // CH
        sc = np.array([max(m.predict(a[i * CH:(i + 1) * CH]).values() or [0]) for i in range(n)])
        for p, (thr, nh) in prof.items():
            hits = 0; last = -100
            for i, s in enumerate(sc):
                hits = hits + 1 if s >= thr else 0
                if hits >= nh and i - last > 25:
                    last = i; hits = 0; stats[p]["trig"] += 1
                    clip = a[max(0, (i - 19) * CH):(i + 4) * CH].tobytes()
                    ok, text, _, why = vc.stage_b(clip, p)
                    if ok: stats[p]["act"] += 1; stats[p]["hits"].append((os.path.basename(f), round(i * CH / 16000), text))
        print(f"{os.path.basename(f)}: {total_s/3600:.2f} h bisher, trig n/s = {stats['normal']['trig']}/{stats['strict']['trig']}, ACT n/s = {stats['normal']['act']}/{stats['strict']['act']} ({time.time()-t0:.0f}s)", flush=True)
    print("ERGEBNIS", folder, f"{total_s/3600:.2f} h")
    for p in prof: print(f"  {p}: Stufe-A-Ausloesungen {stats[p]['trig']}, Aktivierungen nach Stufe B {stats[p]['act']}", stats[p]["hits"][:10])
if __name__ == "__main__": run(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 99)
