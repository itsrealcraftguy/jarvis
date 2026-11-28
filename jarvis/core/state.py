import json, time
from jarvis.core.config import DATA
F = DATA / "state.json"
def get(k, d=None):
    try: return json.loads(F.read_text()).get(k, d)
    except Exception: return d
def put(k, v):
    try: s = json.loads(F.read_text())
    except Exception: s = {}
    s[k] = v; F.write_text(json.dumps(s))
def muted() -> bool:
    u = get("mute_until", 0); return u == -1 or time.time() < u
