"""OmniRoute: lokales KI-Gateway (127.0.0.1:20128, OpenAI-kompatibel) als Cloud-Ausweichweg, wenn ChatGPT ausfaellt.

- Laeuft als Dienst jarvis-omniroute, nur auf dem Server erreichbar, API-Schluessel Pflicht.
- Anbieter verbindet der Chef selbst im OmniRoute-Dashboard; Jarvis nutzt Modell "auto" (OmniRoute waehlt + wechselt bei Ausfall).
- Im lokalen Modus (brain_mode=local) wird OmniRoute NIE benutzt.
- Ohne Werkzeuge (Kalender/Mails): nur Text. Bilder werden mitgeschickt, wenn vorhanden.
"""
import logging, os, time
from pathlib import Path

import httpx

from jarvis.core import state
from jarvis.core.config import DATA

log = logging.getLogger("jarvis.omniroute")
URL = os.environ.get("JARVIS_OMNIROUTE_URL", "http://127.0.0.1:20128/v1")
KEY_FILE = DATA / "secrets" / "omniroute_key"
MODEL = os.environ.get("JARVIS_OMNIROUTE_MODEL", "auto")
_down_until = 0.0
LAST = {"model": "", "provider": "", "ms": 0, "t": 0.0}


def brain_mode() -> str:
    return "local" if state.get("brain_mode", "cloud") == "local" else "cloud"


def _key() -> str:
    try:
        return KEY_FILE.read_text().strip()
    except OSError:
        return ""


def save_key(key: str) -> bool:
    """Schluessel speichern, aber nur wenn OmniRoute ihn akzeptiert (GET /models)."""
    key = key.strip()
    try:
        r = httpx.get(f"{URL}/models", headers={"Authorization": f"Bearer {key}"}, timeout=8)
    except httpx.HTTPError:
        return False
    if r.status_code != 200:
        return False
    KEY_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    KEY_FILE.write_text(key)
    os.chmod(KEY_FILE, 0o600)
    return True


def usable() -> bool:
    return brain_mode() == "cloud" and bool(_key()) and time.time() >= _down_until


async def ask(prompt: str, system: str = "", images=None, timeout: float = 45, max_tokens: int = 700) -> str:
    """-> Antworttext oder '' (nie eine Ausnahme nach aussen)."""
    global _down_until
    if not usable():
        return ""
    content = [{"type": "text", "text": prompt}]
    content += [{"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}} for mime, data in images or ()]
    body = {"model": MODEL, "max_tokens": max_tokens,
            "messages": ([{"role": "system", "content": system}] if system else []) +
                        [{"role": "user", "content": content if images else prompt}]}
    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=timeout) as c:
            r = await c.post(f"{URL}/chat/completions", json=body, headers={"Authorization": f"Bearer {_key()}"})
        if r.status_code != 200:
            log.warning("OmniRoute %s: %s", r.status_code, r.text[:160])
            if r.status_code in (401, 403): _down_until = time.time() + 600
            elif r.status_code >= 500 or r.status_code == 429: _down_until = time.time() + 60
            return ""
        d = r.json()
        txt = (d.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        LAST.update(model=d.get("model", ""), provider=r.headers.get("X-OmniRoute-Decision", "")[:120],
                    ms=int((time.monotonic() - t0) * 1000), t=time.time())
        log.info("OmniRoute-Antwort (%s, %d ms)", LAST["model"], LAST["ms"])
        try:
            from jarvis.brain import metrics
            metrics.record("omniroute", LAST["model"], LAST["ms"] / 1000, tokens=(d.get("usage") or {}).get("completion_tokens"), chars=len(txt))
        except Exception: pass
        return txt.strip()
    except (httpx.HTTPError, ValueError) as e:
        log.warning("OmniRoute nicht erreichbar: %s", str(e)[:120])
        _down_until = time.time() + 60
        return ""


def status() -> dict:
    """Fuer Kontrollzentrum/HUD: echte Werte, nichts geschaetzt."""
    up = False
    try:
        up = httpx.get(f"{URL}/models", headers={"Authorization": f"Bearer {_key()}"}, timeout=3).status_code == 200 if _key() else \
             httpx.get(f"{URL}/models", timeout=3).status_code in (200, 401)
    except httpx.HTTPError:
        pass
    return {"mode": brain_mode(), "running": up, "key": bool(_key()), "last": dict(LAST)}
