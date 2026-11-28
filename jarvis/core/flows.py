"""Live-Ereignisse fuer die Gehirn-Seite: was fliesst wohin (Telegram -> Gespraeche, Mail -> Mails, ...). Nur im Core-Prozess aktiv."""
import asyncio, collections, time
EVENTS = collections.deque(maxlen=200); CLIENTS: set = set(); LOOP = None
def _post(ev):
    if LOOP is None: return
    try: LOOP.call_soon_threadsafe(lambda: asyncio.ensure_future(send(ev)))
    except RuntimeError: pass
def emit(src: str, dst: str, label: str, kind: str = "in"):
    ev = {"type": "flow", "ts": time.time(), "src": src, "dst": dst, "label": (label or "").strip()[:160], "kind": kind}
    if LOOP is not None: EVENTS.append(ev)
    _post(ev)
def dirty():
    try:
        from jarvis.core import brain_graph; brain_graph._cache["t"] = 0
    except Exception: pass
    _post({"type": "brain_dirty"})
async def send(ev):
    for w in list(CLIENTS):
        try: await w.send_json(ev)
        except Exception: CLIENTS.discard(w)
