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

def transcribe_hybrid(pcm16: bytes, prompt=None, strict=False) -> str:
    """Server-CPU, schnell: erst 'base' (~0.45 s), bei unsicherem Ergebnis 'small' (~1.2 s)."""
    import numpy as np
    a = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
    def run(name):
        segs, _ = model(name).transcribe(a, language="de", beam_size=1, vad_filter=True, condition_on_previous_text=False, initial_prompt=prompt); segs = list(segs)
        return " ".join(x.text.strip() for x in segs).strip(), (sum(x.avg_logprob for x in segs) / len(segs) if segs else -9.0)
    t, lp = run("base")
    if t and lp >= -0.55 and (len(t.split()) >= 2 or lp >= -0.35) and (not strict or len(t.split()) >= 6): return t   # strict (Telefon): kurze Saetze immer mit small
    t2, lp2 = run("small")
    if t2 and lp2 < -1.1 and len(t2.split()) <= 4: return ""        # Rauschen/Halluzination ("bis zum naechsten Video")
    return t2 if t2 else t

def transcribe_phone(pcm16: bytes, prompt=None) -> str:
    """Telefon: kurze Saetze (< 3 s, dort passieren die meisten Verhoerer) direkt mit 'small' (~1,1 s, 12/15 statt 8/15 richtig), lange mit hybrid (~0,5 s)."""
    import numpy as np
    if len(pcm16) / 32000 >= 3.0 or len(pcm16) / 32000 < 1.2: return transcribe_hybrid(pcm16, prompt=prompt)   # ganz kurz (Hallo/Ja/Danke): base reicht, ~0,4 s
    a = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
    segs, _ = model("small").transcribe(a, language="de", beam_size=1, vad_filter=True, condition_on_previous_text=False, initial_prompt=prompt); segs = list(segs)
    t = " ".join(x.text.strip() for x in segs).strip()
    if t and segs and sum(x.avg_logprob for x in segs) / len(segs) < -1.1 and len(t.split()) <= 4: return ""   # Rauschen/Halluzination
    return t

def transcribe_auto(pcm16: bytes) -> tuple[str, str]:
    """Sprache selbst erkennen (Dolmetscher, Antworten in der Sprache des Chefs). -> (text, sprachcode).
    Schnell: kleines Modell erkennt nur die Sprache (~0,1 s); Deutsch laeuft dann ueber die normale Erkennung."""
    import numpy as np
    a = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
    try:
        lang, prob, _ = model("base").detect_language(a[: 16000 * 8])
    except Exception:
        _, info = model("base").transcribe(a[: 16000 * 8], language=None, beam_size=1, vad_filter=True); lang, prob = info.language, info.language_probability
    if lang == "de" or prob < 0.75: return transcribe_phone(pcm16), "de"
    segs, _ = model("small").transcribe(a, language=lang, beam_size=1, vad_filter=True, condition_on_previous_text=False); segs = list(segs)
    return " ".join(x.text.strip() for x in segs).strip(), lang
