"""ElevenLabs-Stimme (Flash v2.5, gestreamt, PCM 24 kHz) fuers Telefon.
- Kurze Saetze (Fuellsaetze, Begruessungen) werden auf der Platte zwischengespeichert -> kosten nur einmal Zeichen.
- Zaehlt verbrauchte Zeichen; ist das Kontingent (fast) leer oder kommt ein Fehler, faellt Jarvis auf die alte Stimme zurueck.
Schluessel: ELEVENLABS_API_KEY in /etc/jarvis/.env. Stimme: state 'el_voice' (per "nimm Stimme X")."""
import hashlib, logging, os, time, datetime as dt, httpx
from jarvis.core import state
from jarvis.core.config import DATA
log = logging.getLogger("jarvis.eleven")
API = "https://api.elevenlabs.io"; MODEL = "eleven_multilingual_v2"; RESERVE = 300
CACHE = DATA / "elcache"; CACHE.mkdir(exist_ok=True)

def _key() -> str: return os.environ.get("ELEVENLABS_API_KEY", "")
def _h() -> dict: return {"xi-api-key": _key()}
def voice() -> str: return state.get("el_voice") or os.environ.get("ELEVENLABS_VOICE", "")

def _month() -> str: return dt.date.today().strftime("%Y-%m")
def used() -> int:
    u = state.get("el_used", {}) or {}
    return int(u.get(_month(), 0))
def _add(n: int):
    u = state.get("el_used", {}) or {}; u[_month()] = int(u.get(_month(), 0)) + n; state.put("el_used", dict(list(u.items())[-6:]))

def quota() -> dict:
    """Echtes Kontingent laut ElevenLabs (falls der Schluessel 'User lesen' darf), sonst eigene Zaehlung."""
    try:
        r = httpx.get(API + "/v1/user/subscription", headers=_h(), timeout=8)
        if r.status_code == 200:
            j = r.json(); left = int(j.get("character_limit", 0)) - int(j.get("character_count", 0))
            state.put("el_left", [time.time(), left]); return {"left": left, "limit": int(j.get("character_limit", 0)), "source": "elevenlabs"}
    except Exception: pass
    return {"left": 10000 - used(), "limit": 10000, "source": "geschätzt"}

def active(text: str = "", *, minimum: int = 0) -> bool:
    if not _key() or not voice(): return False
    if state.get("brain_mode", "cloud") == "local": return False          # Lokal-Modus: keine Cloud-Stimme
    if time.time() < float(state.get("el_off_until", 0) or 0): return False
    left = (state.get("el_left") or [0, None])[1]
    if left is None: left = 10000 - used()
    return left - max(len(text), minimum) > RESERVE

def desktop_available() -> bool:
    # Decide by the same budget for short and long replies, instead of alternating
    # voices depending on how much text happens to be in each answer.
    return active(minimum=600)

def pause_after_connection_failure():
    _off(120, "Verbindungsfehler")

def _off(sec: float, why: str):
    state.put("el_off_until", time.time() + sec); log.warning("ElevenLabs aus (%s) fuer %.0f Min", why, sec / 60)

def _cache_path(text: str):
    return CACHE / (hashlib.sha1(f"{voice()}|{MODEL}|{text}".encode()).hexdigest() + ".pcm")

async def stream(text: str):
    """PCM s16le 24 kHz in Stuecken. Wirft Exception bei Fehler (Aufrufer faellt zurueck)."""
    text = text.strip()
    cp = _cache_path(text) if len(text) <= 200 else None
    if cp and cp.exists():
        data = cp.read_bytes()
        for i in range(0, len(data), 4800): yield data[i:i + 4800]
        return
    body = {"text": text, "model_id": MODEL, "language_code": "de", "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "use_speaker_boost": True}}
    buf = b""
    async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=4)) as c:
        async with c.stream("POST", f"{API}/v1/text-to-speech/{voice()}/stream", params={"output_format": "pcm_24000"}, headers=_h(), json=body) as r:
            if r.status_code != 200:
                msg = (await r.aread())[:200].decode(errors="ignore")
                if r.status_code in (401, 403) or "quota" in msg.lower() or "limit" in msg.lower(): _off(6 * 3600, f"{r.status_code} {msg[:60]}")
                else: _off(300, f"{r.status_code}")
                raise RuntimeError(f"elevenlabs {r.status_code}")
            async for ch in r.aiter_bytes():
                if ch: buf += ch; yield ch
    _add(len(text))
    left = (state.get("el_left") or [0, None])[1]
    if left is not None: state.put("el_left", [time.time(), left - len(text)])
    if cp and buf: cp.write_bytes(buf)

def mp3(text: str) -> bytes:
    """Ganzer Satz als MP3 44,1 kHz (fuer WhatsApp-Sprachnachrichten: volle Qualitaet). Wirft Exception bei Fehler."""
    body = {"text": text.strip(), "model_id": MODEL, "language_code": "de", "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "use_speaker_boost": True}}
    r = httpx.post(f"{API}/v1/text-to-speech/{voice()}", params={"output_format": "mp3_44100_128"}, headers=_h(), json=body, timeout=60)
    if r.status_code != 200:
        if r.status_code in (401, 402, 403) or "quota" in r.text.lower(): _off(6 * 3600, f"{r.status_code}")
        raise RuntimeError(f"elevenlabs {r.status_code}")
    _add(len(text))
    left = (state.get("el_left") or [0, None])[1]
    if left is not None: state.put("el_left", [time.time(), left - len(text)])
    return r.content

def voices(lang: str = "de") -> list[dict]:
    r = httpx.get(API + "/v1/voices", headers=_h(), timeout=10); r.raise_for_status()
    out = []
    for v in r.json().get("voices", []):
        labels = v.get("labels") or {}
        out.append({"id": v["voice_id"], "name": v.get("name", ""), "gender": labels.get("gender", ""), "accent": labels.get("accent", ""), "desc": labels.get("description", "") or labels.get("descriptive", ""), "use": labels.get("use_case", "")})
    return out
