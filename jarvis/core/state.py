"""Zustand (state.json) - sicher fuer mehrere Prozesse (Kern, Telefon, MCP, Tests):
- Schreiben unter Dateisperre (fcntl), lesen -> aendern -> schreiben am Stueck
- atomar: erst in Temp-Datei, dann os.replace (nie halb geschriebene Datei)
- kaputte/leere Datei beim Lesen -> nie mit {} ueberschreiben, sondern aus Sicherung lesen
- stuendliche Sicherungskopien (state.json.1h, 24 Stueck)"""
import fcntl, json, os, time
from jarvis.core.config import DATA
F = DATA / "state.json"

def _lockfile(): return F.with_suffix(".lock")

def _read() -> dict:
    for _ in range(5):
        try:
            txt = F.read_text()
            return json.loads(txt) if txt.strip() else {}
        except FileNotFoundError: return {}
        except Exception: time.sleep(0.05)
    for b in sorted(F.parent.glob(F.name + ".bak*"), key=lambda p: p.stat().st_mtime, reverse=True):
        try: return json.loads(b.read_text())
        except Exception: continue
    raise RuntimeError("state.json unlesbar")

def _backup():
    try:
        h = time.strftime("%H"); b = F.parent / f"{F.name}.bak{h}"
        if not b.exists() or time.time() - b.stat().st_mtime > 3000:
            tmp = b.with_suffix(".tmp"); tmp.write_text(F.read_text()); os.replace(tmp, b)
    except Exception: pass

def get(k, d=None):
    try: return _read().get(k, d)
    except Exception: return d

def update(k, change, *, default=None):
    """Read and update one value while holding the state-file lock."""
    F.parent.mkdir(parents=True, exist_ok=True)
    with open(_lockfile(), "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            s = _read()                         # wirft lieber, als alles mit {} zu ueberschreiben
            if F.exists() and len(s) >= 3: _backup()
            s[k] = change(s.get(k, default))
            tmp = F.with_name(f".{F.name}.{os.getpid()}.tmp"); tmp.write_text(json.dumps(s)); os.replace(tmp, F)
        finally: fcntl.flock(lk, fcntl.LOCK_UN)

def put(k, v):
    update(k, lambda _: v)

def muted() -> bool:
    u = get("mute_until", 0); return u == -1 or time.time() < u
