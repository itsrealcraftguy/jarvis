"""Lokaler TTS-Dienst (Qwen3-TTS, Sprecher Dylan) auf der GPU. Protokoll (localhost:8765): Anfrage = JSON-Zeile {"text": ...};
Antwort = pro Satz [4 Byte Laenge][PCM s16le 24 kHz], Ende = Laenge 0."""
import asyncio, json, re, struct, sys, time, threading
import numpy as np, torch
from num2words import num2words
from qwen_tts import Qwen3TTSModel
INSTR = "ruhig, höflich, trocken, wie ein britischer Butler-Assistent; natürlicher Sprechfluss, keine Pause vor der Anrede"
M = None; LOCK = threading.Lock()
LEX = [(r"\bJarvis\b", "Dscharwis"), (r"\bEduPage\b", "Edjupädsch"), (r"\bMinecraft\b", "Meinkräft"), (r"\bGmail\b", "Dschimehl"), (r"\bWireGuard\b", "Weierguard"),
       (r"\bDiscord\b", "Diskord"), (r"\bFirefox\b", "Feierfox"), (r"\bGoogle\b", "Guhgel"), (r"\bCodex\b", "Kohdex"), (r"\bWLAN\b", "Wehlahn"), (r"\bHUD\b", "Hatt Juh Di"), (r"\bPC\b", "Peh Zeh")]
def normalize(t: str) -> str:
    for pat, rep in LEX: t = re.sub(pat, rep, t)
    t = re.sub(r",\s+(Chef)\b", r" \1", t)
    t = re.sub(r"(\d+)\s*Uhr\s*(\d+)", lambda m: f"{num2words(int(m.group(1)), lang='de')} Uhr {num2words(int(m.group(2)), lang='de')}", t)
    t = re.sub(r"(\d+)\s*Uhr", lambda m: f"{num2words(int(m.group(1)), lang='de')} Uhr", t)
    t = re.sub(r"(\d+)\s*%", lambda m: f"{num2words(int(m.group(1)), lang='de')} Prozent", t)
    t = re.sub(r"\d+", lambda m: num2words(int(m.group(0)), lang="de"), t)
    return re.sub(r"[*_#`]", "", t).strip()
def sentences(t: str):
    """Erster Chunk kurz (schneller erster Ton), spaetere Chunks laenger (natuerlicher). Trennung an Satzzeichen und Kommas."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?;:,])\s+", t) if p.strip()]; out = []; first = True
    for p in parts:
        limit = 28 if first and not out else 90
        if out and len(out[-1]) + len(p) + 1 <= limit and not out[-1].endswith((".", "!", "?")): out[-1] += " " + p
        else: out.append(p)
        if len(out) > 1: first = False
    return out
def synth(text: str) -> bytes:
    with LOCK:
        wavs, sr = M.generate_custom_voice(text=text, speaker="dylan", language="german", instruct=INSTR)
    a = np.asarray(wavs[0], dtype=np.float32)
    if sr != 24000:
        import torchaudio; a = torchaudio.functional.resample(torch.from_numpy(a), sr, 24000).numpy()
    idx = np.where(np.abs(a) > 0.008)[0]
    if len(idx): a = a[max(0, idx[0] - 600): idx[-1] + 2400]
    n = min(len(a), 1800); a[-n:] *= np.linspace(1, 0, n)
    return (np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()
async def handle(r, w):
    try:
        req = json.loads((await r.readline()).decode()); t0 = time.time()
        for i, s in enumerate(sentences(normalize(req["text"]))):
            pcm = await asyncio.to_thread(synth, s)
            if i == 0: print(f"erster Satz nach {time.time()-t0:.2f}s ({len(pcm)/48000:.1f}s Audio)", flush=True)
            w.write(struct.pack("<I", len(pcm)) + pcm); await w.drain()
        w.write(struct.pack("<I", 0)); await w.drain()
    except Exception as e: print("Fehler:", e, flush=True)
    finally: w.close()
async def main():
    global M
    print("lade Qwen3-TTS ...", flush=True)
    M = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", device_map="cuda:0", dtype=torch.bfloat16)
    for t in ("Okay, Chef.", "Es ist zehn Uhr dreißig, Chef. Das ist ein kurzer Aufwärmtest."): synth(t)
    srv = await asyncio.start_server(handle, "127.0.0.1", 8765); print("TTS bereit", flush=True)
    async with srv: await srv.serve_forever()
if __name__ == "__main__": asyncio.run(main())
