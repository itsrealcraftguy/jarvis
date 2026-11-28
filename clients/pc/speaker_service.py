"""Sprecherverifikation (SpeechBrain ECAPA) auf der GPU. localhost:8766. Anfrage: [4 Byte Laenge][PCM s16le 16k] -> Antwort: JSON-Zeile {"score": cos|null}.
Profil: ~/jarvis-pc/speaker/profile.npy (Mittel der Embeddings aus enroll/pos + enroll/free). Neu berechnen: python speaker_service.py --enroll"""
import asyncio, glob, json, os, struct, sys, wave
import numpy as np, torch
from speechbrain.inference.speaker import EncoderClassifier
D = os.path.expanduser("~/jarvis-pc/speaker"); os.makedirs(D, exist_ok=True); PROFILE = f"{D}/profile.npy"
M = None
def emb(pcm16: bytes) -> np.ndarray:
    a = torch.from_numpy(np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0).unsqueeze(0).to("cpu")
    with torch.no_grad(): e = M.encode_batch(a).squeeze().cpu().numpy()
    return e / (np.linalg.norm(e) + 1e-9)
def load(): global M; M = EncoderClassifier.from_hparams(source="speechbrain/spkrec-ecapa-voxceleb", savedir=f"{D}/model", run_opts={"device": "cpu"})
def wavs_to_chunks(path, secs=3.0):
    w = wave.open(path); a = w.readframes(w.getnframes()); w.close(); step = int(16000 * 2 * secs)
    return [a[i:i + step] for i in range(0, max(1, len(a) - step // 2), step) if len(a[i:i + step]) > 16000 * 2 * 1.0]
def enroll(folders):
    es = []
    for f in sorted(sum([glob.glob(os.path.expanduser(x) + "/**/*.wav", recursive=True) for x in folders], [])):
        for ch in wavs_to_chunks(f): es.append(emb(ch))
    if not es: print("keine Aufnahmen gefunden"); return
    E = np.stack(es); p = E.mean(0); p /= np.linalg.norm(p); np.save(PROFILE, p)
    sc = E @ p; print(f"Profil aus {len(es)} Abschnitten; Selbstaehnlichkeit min {sc.min():.2f} mittel {sc.mean():.2f}")
async def handle(r, w):
    try:
        n = struct.unpack("<I", await r.readexactly(4))[0]; pcm = await r.readexactly(n)
        if not os.path.exists(PROFILE): out = {"score": None}
        else: out = {"score": float(emb(pcm) @ np.load(PROFILE))}
        w.write((json.dumps(out) + "\n").encode()); await w.drain()
    except Exception as e: print("Fehler:", e, flush=True)
    finally: w.close()
async def main():
    load(); emb(b"\x00\x01" * 16000); srv = await asyncio.start_server(handle, "127.0.0.1", 8766); print("Sprecherdienst bereit", flush=True)
    async with srv: await srv.serve_forever()
if __name__ == "__main__":
    if "--enroll" in sys.argv: load(); enroll(sys.argv[sys.argv.index("--enroll") + 1:] or ["~/jarvis-pc/enroll"])
    else: asyncio.run(main())
