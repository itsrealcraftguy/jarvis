"""Standort ueber OwnTracks (App am Handy, Sparmodus 'Significant changes' + Orte/Regionen), per VPN nur zu Jarvis.
Gespeichert wird nur die letzte Position und die letzten ~30 Punkte fuer die Heimweg-Schaetzung, keine Historie.
Koordinaten gehen nie an ChatGPT oder ins Gehirn."""
import math, time, logging
from jarvis.core import state
log = logging.getLogger("jarvis.location")

def _dist(a, b) -> float:
    R = 6371000.0; la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))

def regions() -> dict: return state.get("loc_regions", {}) or {}
def home():
    r = regions()
    for k, v in r.items():
        if k.lower() in ("zuhause", "daheim", "home", "zu hause"): return (v["lat"], v["lon"])
    h = state.get("loc_home"); return tuple(h) if h else None

def handle(p: dict) -> None:
    t = p.get("_type")
    if t in ("waypoint", "waypoints"):
        r = regions()
        for w in ([p] if t == "waypoint" else p.get("waypoints", [])):
            if w.get("desc") and w.get("lat") is not None: r[w["desc"]] = {"lat": w["lat"], "lon": w["lon"], "rad": w.get("rad", 100)}
        state.put("loc_regions", r); log.info("Orte aktualisiert: %s", ", ".join(r)); return
    if t == "location" and p.get("lat") is not None:
        pt = [float(p["lat"]), float(p["lon"]), int(p.get("tst") or time.time()), int(p.get("acc") or 0), p.get("vel"), p.get("batt")]
        trail = [x for x in (state.get("loc_trail", []) or []) if time.time() - x[2] < 3 * 3600][-29:] + [pt]
        state.put("loc_trail", trail); state.put("loc_last", pt)
        try:                                                     # Zuhause lernen: Handy im Heim-WLAN + genaue Position
            from jarvis.integrations import presence
            if presence.is_home() and pt[3] and pt[3] < 80 and not regions().get("Zuhause"): state.put("loc_home", pt[:2])
        except Exception: pass
        for reg in p.get("inregions", []) or []: _enter(reg, quiet=True)
        _geofence(pt)
        return
    if t == "transition" and p.get("desc"):
        (_enter if p.get("event") == "enter" else _leave)(p["desc"])

def _geofence(pt):
    """Orte selbst pruefen (Jarvis-Orte, auch ohne Region in der App). Ungenaue Punkte (>250 m) ignorieren."""
    if pt[3] and pt[3] > 250: return
    cur = set(state.get("loc_in", []) or [])
    for name, r in regions().items():
        d = _dist(pt[:2], (r["lat"], r["lon"])); rad = max(80, r.get("rad", 100))
        if d <= rad and name not in cur: _enter(name)
        elif d > rad + 150 and name in cur: _leave(name)          # Puffer gegen Flattern

def add_place(name: str, lat: float, lon: float, rad: int = 120, addr: str = "") -> None:
    r = regions(); r[name] = {"lat": lat, "lon": lon, "rad": rad, "addr": addr}; state.put("loc_regions", r)
    if name.lower() in ("zuhause", "daheim", "home"): state.put("loc_home", [lat, lon])

def remove_place(name: str) -> bool:
    r = regions(); hit = [k for k in r if k.lower() == name.lower()]
    for k in hit: r.pop(k)
    state.put("loc_regions", r); return bool(hit)

def geocode(q: str):
    """Adresse/Name -> (lat, lon, anzeige) ueber OpenStreetMap Nominatim (nur der Suchbegriff wird gesendet)."""
    import json, urllib.parse, urllib.request
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": q, "format": "json", "limit": 1, "countrycodes": "de", "accept-language": "de"})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "JarvisSelfHosted/1.0 (private home assistant)"}), timeout=10) as r: j = json.loads(r.read())
    if not j: return None
    return float(j[0]["lat"]), float(j[0]["lon"]), j[0].get("display_name", "")[:120]

def save_here(name: str) -> str:
    last = state.get("loc_last")
    if not last or time.time() - last[2] > 900: return "Ich habe gerade keine frische Position von Ihnen, Chef. Öffnen Sie kurz OwnTracks, dann noch einmal."
    if last[3] and last[3] > 100: return f"Die Position ist gerade zu ungenau ({last[3]} Meter), Chef. Probier's draußen nochmal."
    add_place(name, last[0], last[1]); return f"Gespeichert, Chef: „{name}“ ist hier. Ich merke ab jetzt, wenn Sie kommen oder gehen."

def places_context() -> str:
    """Fuer ChatGPT: Orte mit Adresse und Luftlinie ab Zuhause (keine Koordinaten)."""
    h = home(); out = []
    for n, r in regions().items():
        if n.lower() == "zuhause": continue
        km = f", Luftlinie {_dist(h, (r['lat'], r['lon'])) / 1000:.0f} km" if h else ""
        out.append(f"{n} ({r.get('addr') or 'ohne Adresse'}{km})")
    return "; ".join(out)
def list_places() -> str:
    r = regions()
    return ("Deine Orte, Chef: " + ", ".join(r) + ".") if r else "Sie haben noch keine Orte gespeichert, Chef."

def _enter(name: str, quiet: bool = False):
    cur = set(state.get("loc_in", []) or [])
    if name in cur and quiet: return
    cur.add(name); state.put("loc_in", sorted(cur)); log.info("Ort betreten: %s", name)
    from jarvis.integrations import presence, lists
    shop = lists.at_shop(name)
    if shop:
        from jarvis.core import notify; notify.text(shop)
    due = presence.take_region(name, "enter")
    if due:
        from jarvis.core import notify; notify.text(f"📍 Sie sind bei {name}, Chef. Sie wollten daran denken: " + "; ".join(x["text"] for x in due) + ".")

def _leave(name: str):
    cur = set(state.get("loc_in", []) or []); cur.discard(name); state.put("loc_in", sorted(cur)); log.info("Ort verlassen: %s", name)
    from jarvis.integrations import presence
    due = presence.take_region(name, "leave")
    if due:
        from jarvis.core import notify; notify.text(f"🚶 Du hast {name} verlassen, Chef. Sie wollten daran denken: " + "; ".join(x["text"] for x in due) + ".")

def _ago(ts: int) -> str:
    m = int((time.time() - ts) / 60)
    return "gerade eben" if m < 2 else f"vor {m} Minuten" if m < 90 else f"vor {round(m / 60)} Stunden"

def eta_home():
    """-> (meter, minuten|None) aus den letzten Punkten (Geschwindigkeit Richtung Zuhause)."""
    h = home(); last = state.get("loc_last")
    if not h or not last: return None
    d = _dist(last[:2], h); trail = state.get("loc_trail", []) or []
    old = [x for x in trail if 300 < last[2] - x[2] < 1800]
    if old:
        o = old[0]; closing = (_dist(o[:2], h) - d) / max(1, last[2] - o[2])        # m/s Richtung Zuhause
        if closing > 0.7: return d, max(1, round(d / closing / 60))
    return d, None

def describe(kind: str = "wo") -> str:
    last = state.get("loc_last")
    if not last: return "Ihren Standort habe ich gerade nicht, Chef. Läuft OwnTracks mit VPN?"
    inr = state.get("loc_in", []) or []
    e = eta_home(); where = f"bei {', '.join(inr)}" if inr else "unterwegs"
    try:
        from jarvis.integrations import presence
        if presence.is_home(): return "Sie sind zu Hause, Chef."
    except Exception: pass
    if not e: return f"Du bist {where}, Chef (Stand {_ago(last[2])}). Wo Zuhause ist, weiß ich noch nicht: leg in OwnTracks einen Ort „Zuhause“ an."
    d, mins = e; km = f"{d / 1000:.1f}".replace(".", ",") + " Kilometer" if d >= 1000 else f"{round(d, -1):.0f} Meter"
    if kind == "eta":
        return (f"Wenn Sie so weitermachen, sind Sie in etwa {mins} Minuten zu Hause, Chef. Noch {km}." if mins else f"Du bist {km} von zu Hause weg und gerade nicht auf dem Heimweg, Chef (Stand {_ago(last[2])}).")
    return f"Du bist {where}, etwa {km} von zu Hause (Stand {_ago(last[2])})" + (f", in rund {mins} Minuten daheim." if mins else ".")
