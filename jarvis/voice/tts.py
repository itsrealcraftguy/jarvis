"""TTS: Gemini (Charon) so viel wie moeglich; bei Limit -> Edge-Fallback + Telegram-Hinweis."""
import asyncio, base64, json, os, re, subprocess, time
import httpx, edge_tts
from jarvis.core.config import CFG, DATA
from jarvis.core import notify
T = CFG["tts"]
STATE = DATA / "tts_state.json"

def prep(text: str) -> str:
    t = re.sub(r"[*_#`]", "", text)
    t = re.sub(r",\s+(Chef)\b", r" \1", t)          # keine Pause vor der Anrede
    return t.strip()

def local_mode() -> bool:
    """Lokal-Modus (Dual-Core): keine Cloud-Stimmen, alles ueber Piper auf dem Server."""
    try:
        from jarvis.core import state as _s; return _s.get("brain_mode", "cloud") == "local"
    except Exception: return False

def _state():
    try: return json.loads(STATE.read_text())
    except Exception: return {}

MODELS = ["gemini-2.5-flash-preview-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview", "gemini-3.8-flash-tts", "gemini-2.5-pro-preview-tts"]   # je Modell eigenes Tageskontingent
def _reset_ts() -> float:
    """Kontingent-Reset: Mitternacht Pazifik = 08:00 UTC (+5 Min)."""
    import datetime as dt
    n = dt.datetime.now(dt.timezone.utc); r = n.replace(hour=8, minute=5, second=0, microsecond=0)
    return (r if r > n else r + dt.timedelta(days=1)).timestamp()
def _free_models():
    lim = _state().get("limited_models", {}); return [m for m in MODELS if time.time() >= lim.get(m, 0)]
def gemini_available() -> bool:
    if local_mode(): return False
    return bool(_free_models())
def _mark_model_limited(model: str):
    st = _state(); st.setdefault("limited_models", {})[model] = _reset_ts(); STATE.write_text(json.dumps(st))
    if not _free_models() and time.time() - st.get("notified", 0) > 3600:
        st["notified"] = time.time(); STATE.write_text(json.dumps(st))
        try: notify.text("Das Gemini-Tageskontingent für Charon ist aufgebraucht, Chef. Ich nutze bis morgen früh um neun die Ersatzstimme.")
        except Exception: pass

def _gemini(text: str, timeout: float, spare: bool = False) -> bytes:
    """spare=True: Hintergrundjob - hoert auf, sobald irgendein Modell sein Tageslimit meldet (Rest bleibt fuer Briefing/Telegram)."""
    if spare and len(_free_models()) <= 2: raise RuntimeError("gemini reserve")
    t0 = time.time()
    try:
        return _gemini_call(text, timeout)
    finally:
        st = _state(); st["lat"] = round(time.time() - t0, 1); STATE.write_text(json.dumps(st))

def _gemini_call(text: str, timeout: float) -> bytes:
    body = {"contents": [{"parts": [{"text": T["gemini_style"] + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": T["gemini_voice"]}}}}}
    for model in _free_models():
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", json=body, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=timeout)
        if r.status_code == 429: _mark_model_limited(model); continue
        r.raise_for_status()
        return _pcm_from(base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]))
    raise RuntimeError("gemini limit")

def _pcm_from(b: bytes) -> bytes:
    """Gemini liefert eine WAV-Datei (RIFF) mit angehaengtem C2PA-Block -> nur den data-Chunk nehmen (sonst Knacken/Kratzen)."""
    if b[:4] != b"RIFF": return b
    import struct
    i, rate = 12, 24000
    while i + 8 <= len(b):
        cid, size = b[i:i+4], struct.unpack("<I", b[i+4:i+8])[0]
        if cid == b"fmt ": rate = struct.unpack("<I", b[i+12:i+16])[0]
        if cid == b"data": return b[i+8:i+8+size] if rate == 24000 else b[i+8:i+8+size]
        i += 8 + size + (size & 1)
    return b[44:]

LEXIKON_EDGE = [(r"\bJarvis\b", "Dscharvis"), (r"\bEduPage\b", "Edju-Pädsch"), (r"\bMinecraft\b", "Meinkräft"), (r"\bGmail\b", "Dschi-Mehl"), (r"\bWireGuard\b", "Weierguard"),
                (r"\bDiscord\b", "Diskord"), (r"\bFirefox\b", "Feierfox"), (r"\bSpotify\b", "Spotifei"), (r"\bTelegram\b", "Telegramm"), (r"\bGoogle\b", "Guhgel"),
                (r"\bCodex\b", "Kohdex"), (r"\bWLAN\b", "Wehlahn"), (r"\bHUD\b", "Hatt Juh Di"), (r"\bPC\b", "Peh Zeh"), (r"\bOK\b|\bOkay\b", "Okeh")]
def edge_fix(text: str) -> str:
    """Brian ist eine englische Stimme: deutsche Zahlwoerter in Lautschrift (sechs -> zeks, vierzig -> fiirtsig)."""
    t = text
    for pat, rep in LEXIKON_EDGE: t = re.sub(pat, rep, t)
    t = re.sub(r"sechs", "zeks", t, flags=re.I); t = re.sub(r"sech(?=z)", "zech", t, flags=re.I)
    t = re.sub(r"sieb(?=(zig|zehn|en|\b))", "ziib", t, flags=re.I)
    t = re.sub(r"vier(?=(zig|zehn|und|t\b|\b))", "fiir", t, flags=re.I); t = re.sub(r"zig\b", "tsig", t, flags=re.I)
    return t

async def _edge(text: str) -> bytes:
    return b"".join([c async for c in synth_stream(text)])

LEXIKON_G = [(r"\bJarvis\b", "Dscharvis"), (r"\bEduPage\b", "Edju Pädsch"), (r"\bMinecraft\b", "Meinkräft"), (r"\bGmail\b", "Dschi Mehl"), (r"\bHUD\b", "Hatt Juh Di"), (r"\bPC\b", "Peh Zeh")]
def _chunks(text: str, limit=170):
    parts = re.split(r"(?<=[.!?;:])\s+", text.strip()); out = []
    for p in parts:
        while len(p) > limit:
            cut = max(p.rfind(", ", 0, limit), p.rfind(" ", 0, limit)); cut = cut if cut > 40 else limit; out.append(p[:cut + 1].strip()); p = p[cut + 1:].strip()
        if out and len(out[-1]) + len(p) + 1 <= limit and not out[-1].endswith((".", "!", "?")): out[-1] += " " + p
        elif p: out.append(p)
    return out
async def google_stream(text: str, *, language: str = "de"):
    """Google-Translate-Stimme (wie beim alten Jarvis): keine Anmeldung, schnell (~0.3 s je Satz), deutsche Aussprache. PCM s16le 24 kHz."""
    if local_mode():
        from jarvis.voice import piper
        async for c in piper.stream(prep(text)): yield c
        return
    import av, urllib.parse
    text = prep(text)
    if language == "de":
        for pat, rep in LEXIKON_G: text = re.sub(pat, rep, text)
    async def fetch(c):
        async with httpx.AsyncClient(timeout=httpx.Timeout(4.0, connect=2.0)) as cl:
            r = await cl.get("https://translate.google.com/translate_tts", params={"ie": "UTF-8", "client": "tw-ob", "tl": language, "q": c}, headers={"User-Agent": "Mozilla/5.0"}); r.raise_for_status(); return r.content
    for mp3 in await asyncio.gather(*(fetch(chunk) for chunk in _chunks(text))):
        codec = av.CodecContext.create("mp3", "r"); rs = av.AudioResampler(format="s16", layout="mono", rate=24000); buf = b""
        for pkt in codec.parse(mp3):
            for fr in codec.decode(pkt):
                for o in rs.resample(fr): buf += bytes(o.planes[0])[: o.samples * 2]
        if buf: yield buf

CH_MIN_CHARS = 35      # kuerzere Saetze: Google-Stimme (Charon nur, wo es sich lohnt)
CH_DAY_BUDGET = 30     # max. Live-Anfragen pro Tag; Rest des Kontingents bleibt fuer Briefing/Telegram
async def _charon_sparsam(text: str):
    """Charon fuer laengere Antworten; gleiche Saetze kommen aus dem Cache (0 Kontingent); Tagesbudget."""
    import hashlib, datetime
    from jarvis.core.config import DATA
    t = prep(text)
    if len(t) < CH_MIN_CHARS or not gemini_available() or _state().get("lat", 0) >= 5.0: return None
    cd = DATA / "gcache"; cd.mkdir(exist_ok=True); f = cd / (hashlib.sha1(t.encode()).hexdigest() + ".pcm")
    if f.exists(): return f.read_bytes()
    st = _state(); day = datetime.date.today().isoformat()
    if st.get("live_day") != day: st["live_day"] = day; st["live_n"] = 0
    if st["live_n"] >= CH_DAY_BUDGET: return None
    st["live_n"] += 1; STATE.write_text(json.dumps(st))
    try:
        pcm = polish(await asyncio.wait_for(asyncio.to_thread(_gemini, t, 150), 6)); f.write_bytes(pcm); return pcm
    except Exception: return None

async def synth_stream(text: str, charon: bool = True):
    """Server-Stimme: je nach Config 'google' (Standard nach Wahl) oder 'edge'; bei Fehler Edge."""
    if local_mode():
        from jarvis.voice import piper
        async for c in piper.stream(prep(text)): yield c
        return
    from jarvis.voice import gctts
    if gctts.active(text):                               # Hauptstimme: Google Chirp 3 HD (gratis bis 1 Mio. Zeichen/Monat)
        try:
            got = False
            async for c in gctts.stream(prep(text)): got = True; yield c
            if got: return
        except Exception as e:
            import logging; logging.getLogger("jarvis.tts").warning("Google-Stimme: %s", str(e)[:120])
    pcm = await _charon_sparsam(text) if charon else None
    if pcm:
        for i in range(0, len(pcm), 4800): yield pcm[i:i + 4800]
        return
    if T.get("server_engine", "edge") == "google":
        try:
            got = False
            async for c in google_stream(text): got = True; yield c
            if got: return
        except Exception: pass
    async for c in edge_stream(text): yield c

async def synth(text: str, live: bool = True) -> bytes:
    """PCM s16le 24 kHz mono."""
    text = prep(text)
    if local_mode():
        from jarvis.voice import piper
        return polish(await piper.synth(text))
    from jarvis.voice import gctts
    if gctts.active(text):
        try: return polish(await gctts.synth(text))
        except Exception as e:
            import logging; logging.getLogger("jarvis.tts").warning("Google-Stimme: %s", str(e)[:120])
    # live nur, wenn Gemini zuletzt schnell genug war; sonst direkt Edge (keine Wartezeit verschenken)
    fast = _state().get("lat", 0) < 5.0
    if not fast and gemini_available() and live and time.time() - _state().get("probe", 0) > 300:
        st = _state(); st["probe"] = time.time(); STATE.write_text(json.dumps(st)); asyncio.create_task(asyncio.to_thread(_gemini, "Test.", 60))
    if gemini_available() and (not live or fast):
        try:
            return polish(await asyncio.wait_for(asyncio.to_thread(_gemini, text, 150), T["gemini_live_timeout_s"] if live else 150))
        except Exception:
            pass           # zu langsam/Fehler -> diese Antwort ueber Edge
    return await _edge(text)

async def edge_stream(text: str):
    """Edge-TTS gestreamt (mp3 -> PCM direkt per PyAV, ohne ffmpeg-Prozess): erster Ton nach ~0.6-0.8 s. PCM s16le 24 kHz mono in kleinen Stuecken."""
    if local_mode():
        from jarvis.voice import piper
        async for c in piper.stream(prep(text)): yield c
        return
    import av
    text = prep(text)
    codec = av.CodecContext.create("mp3", "r"); rs = av.AudioResampler(format="s16", layout="mono", rate=24000); buf = b""
    async for ch in edge_tts.Communicate(edge_fix(text), T["fallback_edge_voice"]).stream():
        if ch["type"] != "audio": continue
        for pkt in codec.parse(ch["data"]):
            for fr in codec.decode(pkt):
                for o in rs.resample(fr): buf += bytes(o.planes[0])[: o.samples * 2]
        if len(buf) >= 2400: yield buf; buf = b""        # >= 50 ms
    if buf: yield buf

def polish(pcm: bytes) -> bytes:
    """Kratzen am Ende vermeiden: letzte 120 ms ausblenden, 150 ms Stille anhaengen."""
    import numpy as np
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    n = min(len(a), int(0.12 * 24000))
    if n: a[-n:] *= np.linspace(1.0, 0.0, n)
    return np.concatenate([a, np.zeros(int(0.15 * 24000), dtype=np.float32)]).astype(np.int16).tobytes()

def pcm_to_ogg(pcm: bytes, path: str):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "pipe:0", "-c:a", "libopus", "-b:a", "32k", path], input=pcm, check=True)
