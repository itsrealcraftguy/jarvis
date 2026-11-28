"""Stufe B (Hinweis-Prompt 'Hey Jarvis.' noetig: ohne Prompt hoert Whisper-de 'Yavis'/'Hijavis'; Fehlalarm-Rate wird im Abnahmetest W1/W2 gemessen): prueft den Audioschnipsel nach Stufe A per Whisper. Nur 'Hey Jarvis' am Satzanfang zaehlt."""
import re, unicodedata
from dataclasses import dataclass
from rapidfuzz import fuzz
from faster_whisper import WhisperModel
import threading
_model = None; _lock = threading.Lock()
def model():
    global _model
    with _lock:
        if _model is None: _model = WhisperModel("small", compute_type="int8", cpu_threads=4)
        return _model

PROFILES = {  # normal / streng (Call-App aktiv); min_prob = mittlere Wortwahrscheinlichkeit der Wake-Woerter
    "normal": dict(ratio=88, min_prob=0.45, max_nospeech=0.35),
    "strict": dict(ratio=93, min_prob=0.60, max_nospeech=0.25),
}
HEY = {"hey", "hei", "he", "hay", "hej", "ey", "hi", "heh"}
def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower()); s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]", " ", s).split().__str__() and " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())

@dataclass
class Result:
    ok: bool; text: str; rest: str; reason: str; logprob: float = 0.0; rest_t: float = -1.0

def match(words: list[str], ratio: int) -> tuple[bool, int]:
    """Gibt (Treffer, Anzahl Wake-Woerter) zurueck. Muss am Anfang stehen."""
    if len(words) >= 2 and words[0] in HEY and fuzz.ratio(words[1], "jarvis") >= ratio: return True, 2
    if len(words) >= 1 and fuzz.ratio(words[0], "heyjarvis") >= ratio: return True, 1
    if len(words) >= 1 and fuzz.ratio(words[0], "jarvis") >= max(ratio, 90): return True, 1     # "Jarvis, ..." ohne Hey
    return False, 0

def check(wav_path: str, profile: str = "normal", lang: str = "de") -> Result:
    P = PROFILES[profile]
    segs, _ = model().transcribe(wav_path, language=lang, beam_size=5, vad_filter=True, condition_on_previous_text=False, word_timestamps=True, initial_prompt="Hey Jarvis.")
    segs = list(segs)
    if not segs: return Result(False, "", "", "keine Sprache")
    text = " ".join(s.text.strip() for s in segs)
    lp = sum(s.avg_logprob for s in segs) / len(segs); ns = max(s.no_speech_prob for s in segs)
    words = norm(text).split()
    ok, n = match(words, P["ratio"])
    if not ok: return Result(False, text, "", "Wake nicht am Anfang", lp)
    ws = [w for sg in segs for w in (sg.words or [])]
    wp = sum(w.probability for w in ws[:n]) / max(1, len(ws[:n])) if ws else 0.0
    if wp < P["min_prob"]: return Result(False, text, "", f"wort-prob {wp:.2f}", lp)
    ns = segs[0].no_speech_prob
    if ns > P["max_nospeech"]: return Result(False, text, "", f"no_speech {ns:.2f}", lp)
    orig = text.split(); rest = " ".join(orig[n:]).strip(" ,.!?;:-")
    rt = ws[n].start if len(ws) > n else -1.0
    return Result(True, text, rest, "ok", lp, rt)
