"""Raumklima NUR LESEN ueber die Homematic-Wandthermostate (Temperatur, Luftfeuchte). Steuert nichts.
Raeume kommen aus den Geraetenamen der CCU (einmal pro Stunde gecacht)."""
import re, time, urllib.request, xmlrpc.client, os
from jarvis.integrations import lights as _lights
CCU = os.environ.get("HOMEMATIC_URL") or _lights.CCU
OWNER_ROOM = os.environ.get("OWNER_ROOM", "kinderzimmer")   # Name des eigenen Zimmers in der CCU
_C = {"t": 0.0, "rooms": {}}
ALIAS = {"mein zimmer": OWNER_ROOM, "meinem zimmer": OWNER_ROOM, "kinderzimmer": OWNER_ROOM, "bad": "badezimmer", "toilette": "wc", "klo": "wc", "wohnzimmer": "wohnzimmer"}

def rooms() -> dict:
    """{'wohnzimmer': 'LEQ...', 'küche': 'LEQ...', ...} aus den CCU-Namen der Wandthermostate."""
    if time.time() - _C["t"] < 3600 and _C["rooms"]: return _C["rooms"]
    script = 'string id; foreach(id, dom.GetObject(ID_DEVICES).EnumUsedIDs()) { var d = dom.GetObject(id); WriteLine(d.Address() # "|" # d.HssType() # "|" # d.Name()); }'
    out = urllib.request.urlopen(urllib.request.Request(CCU.rsplit(":", 1)[0] + ":8181/tclrega.exe", data=script.encode()), timeout=10).read().decode("iso-8859-1")
    r = {}
    for l in out.splitlines():
        p = l.split("|")
        if len(p) == 3 and p[1] == "HM-TC-IT-WM-W-EU":
            name = re.sub(r"(?i)\b(wand)?thermostat\b", "", p[2]).strip().lower() or p[0]
            r[name] = p[0]
    _C.update(t=time.time(), rooms=r); return r

def read(room: str) -> tuple[float, int] | None:
    addr = rooms().get(room)
    if not addr: return None
    v = xmlrpc.client.ServerProxy(CCU, allow_none=True).getParamset(addr + ":1", "VALUES")
    return float(v.get("TEMPERATURE")), int(v.get("HUMIDITY"))

def where(r: str) -> str:
    if r == OWNER_ROOM: return "In deinem Zimmer"
    if r == "küche": return "In der Küche"
    if r in ("wohnzimmer", "flur", "schlafzimmer", "badezimmer", "wc"): return "Im " + ("WC" if r == "wc" else r.capitalize())
    return "Bei " + r.capitalize()
def _num(x): return (f"{x:.1f}").replace(".", ",").replace(",0", "")
def describe(text: str) -> str:
    t = " " + text.lower() + " "
    try: R = rooms()
    except Exception: return "Die Homematic-Zentrale antwortet gerade nicht, Chef."
    want = None
    for a, r in ALIAS.items():
        if a in t: want = r
    for r in R:
        if re.search(rf"\b{re.escape(r)}\b", t): want = r
    hum = re.search(r"feucht", t)
    if want:
        v = read(want)
        if not v: return f"Für {want} habe ich keinen Fühler, Chef."
        return f"{where(want)} sind es {_num(v[0])} Grad bei {v[1]} Prozent Luftfeuchte, Chef."
    vals = {r: read(r) for r in R}
    vals = {r: v for r, v in vals.items() if v}
    if not vals: return "Ich bekomme gerade keine Werte, Chef."
    warm = max(vals, key=lambda r: vals[r][0]); cold = min(vals, key=lambda r: vals[r][0])
    avg = sum(v[0] for v in vals.values()) / len(vals)
    s = f"Im Schnitt {_num(avg)} Grad, Chef. Am wärmsten: {warm.capitalize()} mit {_num(vals[warm][0])}, am kühlsten: {cold.capitalize()} mit {_num(vals[cold][0])} Grad."
    wet = [r for r, v in vals.items() if v[1] >= 65]
    if hum: s += f" Luftfeuchte im Schnitt {round(sum(v[1] for v in vals.values()) / len(vals))} Prozent."
    if hum or wet: s += (" Ziemlich feucht ist es in: " + ", ".join(w.capitalize() for w in wet) + ", da lohnt sich Lüften.") if wet else " Die Luftfeuchte ist überall im grünen Bereich."
    return s
