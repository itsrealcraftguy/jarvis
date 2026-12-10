"""Google Cloud Text-to-Speech, Chirp-3-HD-Stimmen (z. B. de-DE-Chirp3-HD-Charon): Jarvis' Hauptstimme.

- Gratis bis 1 Mio. Zeichen pro Monat (Google-Preisliste). Jarvis zaehlt selbst mit und schaltet bei 900.000 Zeichen
  im Monat ab (dann Ersatzstimme + einmalige Meldung) -> keine Kosten durch Jarvis.
- Schluessel (API-Key, nur fuer Text-to-Speech freigegeben) schickt der Chef per WhatsApp: "Google-Stimme-Schlüssel: …".
  Er wird vor dem Speichern mit einem echten Probesatz geprueft.
- Satzweise erzeugt (erster Ton nach einem Satz), Wiederholungen aus dem Cache (kostet 0 Zeichen).
- Im Lokal-Modus (Dual-Core) nie benutzt.
Ausgabe wie alle Jarvis-Stimmen: PCM s16le 24 kHz mono."""
import base64, hashlib, os, re, time

import httpx

from jarvis.core import state
from jarvis.core.config import DATA

URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
KEY_FILE = DATA / "secrets" / "gctts_key"
CACHE = DATA / "gctts_cache"
VOICE = os.environ.get("JARVIS_GOOGLE_VOICE", "de-DE-Chirp3-HD-Charon")
MONTH_CAP = 900_000                                   # unter der Gratisgrenze von 1 Mio. bleiben
_down_until = 0.0


def _key() -> str:
    try: return KEY_FILE.read_text().strip()
    except OSError: return ""


def voice() -> str:
    return state.get("gctts_voice") or VOICE


def _month() -> str: return time.strftime("%Y-%m")


def used() -> int:
    u = state.get("gctts_used") or {}
    return int(u.get(_month(), 0))


def _add(n: int):
    u = state.get("gctts_used") or {}; m = _month()
    u = {m: int(u.get(m, 0)) + n}                     # nur aktueller Monat
    state.put("gctts_used", u)
    if u[m] >= MONTH_CAP and state.get("gctts_cap_told") != m:
        state.put("gctts_cap_told", m)
        try:
            from jarvis.core import notify
            notify.text(f"🔇 Die Google-Stimme hat diesen Monat {u[m]:,} Zeichen erreicht. Damit keine Kosten entstehen, nehme ich bis Monatsende die Ersatzstimme, Chef.".replace(",", "."))
        except Exception: pass


def active(text: str = "") -> bool:
    if state.get("brain_mode", "cloud") == "local": return False
    return bool(_key()) and time.time() >= _down_until and used() + len(text) < MONTH_CAP


def _sentences(text: str) -> list[str]:
    parts, out = re.split(r"(?<=[.!?])\s+", text.strip()), []
    for p in parts:
        p = p.strip()
        if not p: continue
        while len(p) > 900:                            # API-Grenze grosszuegig unterschreiten
            cut = p.rfind(", ", 0, 900); cut = cut if cut > 200 else 900; out.append(p[:cut + 1]); p = p[cut + 1:].strip()
        if p: out.append(p)
    return out or [text.strip()]


def _pcm_from_wav(b: bytes) -> bytes:
    if b[:4] != b"RIFF": return b
    import struct
    i = 12
    while i + 8 <= len(b):
        cid, size = b[i:i + 4], struct.unpack("<I", b[i + 4:i + 8])[0]
        if cid == b"data": return b[i + 8:i + 8 + size]
        i += 8 + size + (size & 1)
    return b[44:]


async def _one(c: httpx.AsyncClient, sentence: str, key: str) -> bytes:
    global _down_until
    h = hashlib.sha1((voice() + "|" + sentence).encode()).hexdigest()
    f = CACHE / f"{h}.pcm"
    if f.exists(): return f.read_bytes()
    body = {"input": {"text": sentence}, "voice": {"languageCode": voice()[:5], "name": voice()},
            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000}}
    r = await c.post(URL, params={"key": key}, json=body)
    if r.status_code != 200:
        _down_until = time.time() + (3600 if r.status_code in (401, 403) else 120)
        raise RuntimeError(f"Google-Stimme {r.status_code}: {r.text[:120]}")
    pcm = _pcm_from_wav(base64.b64decode(r.json()["audioContent"]))
    _add(len(sentence))
    CACHE.mkdir(parents=True, exist_ok=True); f.write_bytes(pcm)
    return pcm


async def stream(text: str):
    key = _key()
    async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=4)) as c:
        for s in _sentences(text):
            yield await _one(c, s, key)


async def synth(text: str) -> bytes:
    return b"".join([x async for x in stream(text)])


async def save_key(key: str) -> bool:
    """Nur speichern, wenn Google mit dem Schluessel wirklich einen Probesatz spricht."""
    global _down_until
    key = key.strip()
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(URL, params={"key": key}, json={"input": {"text": "Test."}, "voice": {"languageCode": voice()[:5], "name": voice()},
                                                              "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000}})
    except httpx.HTTPError:
        return False
    if r.status_code != 200 or "audioContent" not in r.text: return False
    KEY_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    KEY_FILE.write_text(key); os.chmod(KEY_FILE, 0o600); _down_until = 0.0
    _add(5)
    return True
