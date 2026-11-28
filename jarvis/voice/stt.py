import threading
from faster_whisper import WhisperModel
_m = {}; _lock = threading.Lock()
def model(name="small"):
    with _lock:
        if name not in _m: _m[name] = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=6)
        return _m[name]
def transcribe(path: str, name="small", prompt=None) -> str:
    segs, _ = model(name).transcribe(path, language="de", beam_size=5, vad_filter=True, condition_on_previous_text=False, initial_prompt=prompt)
    return " ".join(s.text.strip() for s in segs).strip()

def transcribe_hybrid(pcm16: bytes, prompt=None) -> str:
    """Server-CPU, schnell: erst 'base' (~0.45 s), bei unsicherem Ergebnis 'small' (~1.2 s)."""
    import numpy as np
    a = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
    def run(name):
        segs, _ = model(name).transcribe(a, language="de", beam_size=1, vad_filter=True, condition_on_previous_text=False, initial_prompt=prompt); segs = list(segs)
        return " ".join(x.text.strip() for x in segs).strip(), (sum(x.avg_logprob for x in segs) / len(segs) if segs else -9.0)
    t, lp = run("base")
    if t and lp >= -0.55 and (len(t.split()) >= 2 or lp >= -0.35): return t
    t2, lp2 = run("small")
    if t2 and lp2 < -1.1 and len(t2.split()) <= 4: return ""        # Rauschen/Halluzination ("bis zum naechsten Video")
    return t2 if t2 else t
