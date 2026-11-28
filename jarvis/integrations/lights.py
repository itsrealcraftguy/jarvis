"""Lichtsteuerung ueber die Homematic-Zentrale (CCU2, XML-RPC Port 2001): Dimm- und Schaltaktoren. Ohne Amazon, nur im Heimnetz."""
import os, re, xmlrpc.client
CCU = os.environ.get("HOMEMATIC_URL", "http://homematic.local:2001")
# Raum -> (Adresse:Kanal, Typ) und Aliase kommen aus /etc/jarvis/lights.json (Vorlage: deploy/lights.example.json)
import json as _json, os as _os
_L = _json.load(open(_os.environ.get("JARVIS_LIGHTS", "/etc/jarvis/lights.json"), encoding="utf-8"))
LAMPS = {k: tuple(v) for k, v in _L["lamps"].items()}
ALIAS = _L.get("alias", {})
DEFAULT_ROOM = _L.get("default_room", next(iter(LAMPS)))
def _srv(): return xmlrpc.client.ServerProxy(CCU, allow_none=True)
def rooms_from(text: str) -> list[str]:
    t = " " + text.lower() + " "
    if re.search(r"\b(alle|überall|ganze wohnung|jedes)\b", t): return [k for k, v in LAMPS.items() if k != "balkon" and v[1] == "dim"] if not re.search(r"balkon", t) else list(LAMPS)
    found = []
    for a in sorted(ALIAS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(a)}\b", t):
            v = ALIAS[a]; found += v if isinstance(v, list) else [v]; t = t.replace(a, " ")
    return list(dict.fromkeys(found))
def level(room: str) -> float:
    addr, kind = LAMPS[room]; return float(_srv().getValue(addr, "LEVEL" if kind == "dim" else "STATE"))
def set_room(room: str, on: bool | None = None, pct: int | None = None):
    addr, kind = LAMPS[room]; s = _srv()
    if kind == "sw": s.setValue(addr, "STATE", bool(on if on is not None else (pct or 0) > 0)); return
    if pct is not None: s.setValue(addr, "LEVEL", max(0, min(100, pct)) / 100.0)
    elif on: s.setValue(addr, "LEVEL", 1.005)          # 1.005 = letzten Dimmwert wiederherstellen
    else: s.setValue(addr, "LEVEL", 0.0)
def step(room: str, delta: int):
    addr, kind = LAMPS[room]
    if kind == "sw": return
    cur = level(room) * 100; set_room(room, pct=int(round(max(5 if delta > 0 and cur < 5 else 0, min(100, cur + delta)))))

def levels_all() -> dict:
    """Alle Lampen mit EINER Anfrage (ReGa-Skript) - viel schneller als einzelne XML-RPC-Aufrufe."""
    import urllib.request
    dim = "\t".join(v[0] for v in LAMPS.values() if v[1] == "dim"); sw = "\t".join(v[0] for v in LAMPS.values() if v[1] == "sw")
    script = ('string a; foreach(a, "' + dim + '") { var o = dom.GetObject("BidCos-RF." # a # ".LEVEL"); WriteLine(a # "|" # o.Value()); } '
              'foreach(a, "' + sw + '") { var o = dom.GetObject("BidCos-RF." # a # ".STATE"); WriteLine(a # "|" # o.Value()); }')
    out = urllib.request.urlopen(urllib.request.Request(CCU.rsplit(":", 1)[0] + ":8181/tclrega.exe", data=script.encode()), timeout=10).read().decode("iso-8859-1")
    vals = {}
    for l in out.splitlines():
        if "|" in l and "<" not in l:
            a, v = l.split("|", 1)
            try: vals[a.strip()] = 1.0 if v.strip() == "true" else 0.0 if v.strip() == "false" else float(v)
            except Exception: pass
    inv = {v[0]: k for k, v in LAMPS.items()}
    return {inv[a]: vals[a] for a in vals if a in inv}
