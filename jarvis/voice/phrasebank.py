"""Vorgerenderte Saetze (Edge-Stimme wie live): haeufige lokale Antworten kommen ohne TTS-Wartezeit (Alexa-Tempo)."""
import asyncio, logging, re
import numpy as np
from num2words import num2words
from jarvis.core.config import DATA
from jarvis.voice import tts
log = logging.getLogger("jarvis.phrasebank")
D = DATA / "phrasebank"; D.mkdir(exist_ok=True)
FIXED = ["Einen Moment, Chef.", "Ja, Chef?", "Ich höre, Chef.", "Bis später, Chef.", "Ich lege dann mal auf, Chef.", "Jarvis hier, Chef.", "Erledigt, Chef.", "Bitte, Chef.", "Okay, Chef.", "Verstanden, Chef. Ich höre nicht mehr zu.", "Pausiert.", "Weiter geht's.", "Lauter.", "Leiser.", "Nächster Titel.", "Screenshot gemacht, Chef.",
         "Getippt, Chef.", "Gestensteuerung ist an.", "Gestensteuerung ist aus.", "Dein Minecraft-Server ist aktuell offline, Chef.", "Abgebrochen, Chef.", "Gelöscht, Chef.", "Das HUD ist offen, Chef.",
         "Dein PC ist gerade nicht verbunden.", "Die Echo ist gerade nicht verbunden, Chef.", "Gemerkt, Chef."] + [f"Desktop {n}, Chef." for n in range(1, 9)] + [f"Lautstärke {n}." for n in (10, 20, 30, 40, 50, 60, 70, 80, 90, 100)]
def _w(n: int) -> str: return num2words(n, lang="de")
def _keys():
    """key -> zu sprechender Text"""
    k = {}
    for t in FIXED: k["f_" + re.sub(r"\W+", "_", t.lower())[:60]] = t
    for h in range(0, 24):
        k[f"h{h:02d}"] = f"Es ist {_w(h)} Uhr,"; k[f"H{h:02d}"] = f"Es ist {_w(h)} Uhr, Chef."
    for m in range(1, 60): k[f"m{m:02d}"] = f"{_w(m)}, Chef."
    return k
def _path(key): return D / f"{key}.pcm"
def _text_key(text: str): return "f_" + re.sub(r"\W+", "_", text.lower())[:60]
def _trim(pcm: bytes) -> bytes:
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32); thr = 250
    idx = np.where(np.abs(a) > thr)[0]
    if len(idx): a = a[max(0, idx[0] - 600): idx[-1] + 2400]
    n = min(len(a), 1800); a[-n:] *= np.linspace(1, 0, n); return a.astype(np.int16).tobytes()
def _gpath(key): return D / f"{key}.g.pcm"
async def build(max_gemini: int = 3):
    import datetime as _dt
    if _dt.datetime.now().hour < 21: max_gemini = 0         # tagsueber kein Charon-Verbrauch: Kontingent gehoert dem Chef
    """1) fehlende Clips sofort mit Edge (Notloesung), 2) Clips mit Charon (Gemini) - korrekte deutsche Aussprache; stoppt bei erstem Tageslimit."""
    keys = _keys()
    for k, t in keys.items():
        if not _path(k).exists():
            try: _path(k).write_bytes(_trim(await tts._edge(t)))
            except Exception as e: log.warning("Edge %s: %s", k, str(e)[:80])
    done = 0
    for k, t in keys.items():
        if _gpath(k).exists(): continue
        if done >= max_gemini: break
        try: pcm = await asyncio.to_thread(tts._gemini, t, 90, True); _gpath(k).write_bytes(_trim(pcm)); done += 1
        except RuntimeError as e: log.info("Phrasebank/Charon gestoppt: %s", e); break
        except Exception as e: log.warning("Charon %s: %s", k, str(e)[:80]); await asyncio.sleep(3)
        await asyncio.sleep(0.5)
    log.info("Phrasebank: %d Charon-Clips neu, gesamt Charon %d / %d", done, len(list(D.glob("*.g.pcm"))), len(keys))
def _load(k, g=False):
    p = _gpath(k) if g else _path(k); return p.read_bytes() if p.exists() else None
def keys_for(text: str):
    """Schluessel der Bausteine fuer diesen Antworttext (oder None)."""
    t = text.strip(); m = re.fullmatch(r"Es ist (\d{1,2}) Uhr (\d{1,2}), Chef\.", t)
    if m: return [f"h{int(m.group(1)):02d}", f"m{int(m.group(2)):02d}"]
    m = re.fullmatch(r"Es ist (\d{1,2}) Uhr, Chef\.", t)
    if m: return [f"H{int(m.group(1)):02d}"]
    k = _text_key(t); return [k] if k in _keys() else None
def _qpath(key): return D / f"{key}.q.pcm"
def compose(text: str, prefer: str = "q") -> bytes | None:
    """PCM (24 kHz s16le) aus vorgerenderten Teilen. prefer='q': Dylan (PC-Stimme), 'edge': Brian (Server-Stimme, ohne PC). Keine Stimmenmischung im Satz."""
    parts = keys_for(text)
    if not parts: return None
    ql = lambda k: _qpath(k).read_bytes() if _qpath(k).exists() else None
    el = lambda k: _load(k, False)
    gl = lambda k: _load(k, True)                          # Charon-Clips (falls schon gerendert) vor der Google-Stimme
    for loader in ((ql, gl, el) if prefer == "q" else (gl, el, ql)):
        clips = [loader(k) for k in parts]
        if all(clips): return b"".join(clips)
    return None
