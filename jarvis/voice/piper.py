"""Lokale Stimme fuer den Lokal-Modus: Piper (separater Dienst jarvis-piper auf 127.0.0.1:5005, eigene venv, GPL-3.0).
Jarvis spricht nur per HTTP mit dem Dienst (keine Einbindung als Bibliothek). Ausgabe wie alle Jarvis-Stimmen: PCM s16le 24 kHz mono."""
import re

import httpx
import numpy as np

URL = "http://127.0.0.1:5005/synthesize"
SRC_RATE = 22050


def _sentences(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    return parts or [text.strip()]


def _wav_to_pcm24(wav: bytes) -> bytes:
    import io, wave
    with wave.open(io.BytesIO(wav)) as w:
        rate, data = w.getframerate(), w.readframes(w.getnframes())
    a = np.frombuffer(data, dtype=np.int16).astype(np.float32)
    if rate != 24000 and len(a):
        n = int(len(a) * 24000 / rate)
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a)
    return np.clip(a, -32768, 32767).astype(np.int16).tobytes()


async def stream(text: str):
    """Satzweise erzeugen -> erster Ton nach etwa einem halben Satz Rechenzeit."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=2)) as c:
        for s in _sentences(text):
            r = await c.post(URL, json={"text": s}); r.raise_for_status()
            yield _wav_to_pcm24(r.content)


async def synth(text: str) -> bytes:
    return b"".join([c async for c in stream(text)])


def available() -> bool:
    try:
        return httpx.get("http://127.0.0.1:5005/info", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False
