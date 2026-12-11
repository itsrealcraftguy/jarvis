"""Jarvis Web Access: temporaere Sitzungen fuer fremde Computer (ohne Installation, ohne dauerhaften Login).

- Code: "Web-Zugang" per WhatsApp/Telegram -> 6-stelliger Einmal-Code, 5 Minuten gueltig, hoechstens 5 Fehlversuche.
- Sitzung: zufaelliges Token, hoechstens 2 Stunden, nur als Hash gespeichert; im Browser nur im Tab (sessionStorage).
- Rechte: nur Chat/Bilder/Dateien schicken und Befehle suchen (KEIN Gedaechtnis-Bearbeiten, keine Mission-Control-Aktionen).
- "Web-Sitzungen beenden" wirft sofort alle raus."""
import hashlib, hmac, secrets, socket, time

from jarvis.core import state

CODE_TTL, SESSION_TTL, MAX_TRIES = 300, 2 * 3600, 5


def _h(t: str) -> str: return hashlib.sha256(t.encode()).hexdigest()


def request_code() -> str:
    code = f"{secrets.randbelow(1_000_000):06d}"
    state.put("web_code", {"h": _h(code), "until": time.time() + CODE_TTL, "tries": 0})
    return code


def login(code: str) -> str | None:
    c = state.get("web_code") or {}
    if not c or time.time() > float(c.get("until", 0)): return None
    if not hmac.compare_digest(c.get("h", ""), _h(str(code).strip())):
        c["tries"] = int(c.get("tries", 0)) + 1
        state.put("web_code", c if c["tries"] < MAX_TRIES else {})        # nach 5 Fehlversuchen verbrannt
        return None
    state.put("web_code", {})                                              # einmalig
    tok = secrets.token_urlsafe(32)
    S = {h: s for h, s in (state.get("web_sessions") or {}).items() if time.time() < float(s.get("until", 0))}
    S[_h(tok)] = {"until": time.time() + SESSION_TTL, "created": time.time()}
    state.put("web_sessions", S)
    return tok


def valid(tok: str) -> bool:
    if not tok: return False
    s = (state.get("web_sessions") or {}).get(_h(tok))
    return bool(s) and time.time() < float(s.get("until", 0))


def logout(tok: str):
    S = state.get("web_sessions") or {}; S.pop(_h(tok or ""), None); state.put("web_sessions", S)


def revoke_all() -> int:
    n = len([1 for s in (state.get("web_sessions") or {}).values() if time.time() < float(s.get("until", 0))])
    state.put("web_sessions", {}); state.put("web_code", {}); return n


def in_use() -> bool:
    """Gueltiger Code oder mindestens eine gueltige Sitzung."""
    c = state.get("web_code") or {}
    if c and time.time() < float(c.get("until", 0)): return True
    return any(time.time() < float(x.get("until", 0)) for x in (state.get("web_sessions") or {}).values())


def base_url() -> str:
    """Adresse fuer den Link: JARVIS_WEB_URL (z. B. spaeter ein Tunnel), sonst die eigene Heimnetz-Adresse."""
    import os
    u = os.environ.get("JARVIS_WEB_URL", "").rstrip("/")
    if u: return u
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]
        return f"http://{ip}:8080"
    except OSError:
        return "http://jarvis:8080"
