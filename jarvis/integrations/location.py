"""Standort ueber OwnTracks (App am Handy, Sparmodus 'Significant changes' + Orte/Regionen), per VPN nur zu Jarvis.
Gespeichert wird nur die letzte Position und die letzten ~30 Punkte fuer die Heimweg-Schaetzung, keine Historie.
Koordinaten gehen nie an Claude oder ins Gehirn."""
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
        return
    if t == "transition" and p.get("desc"):
        (_enter if p.get("event") == "enter" else _leave)(p["desc"])

def _enter(name: str, quiet: bool = False):
    cur = set(state.get("loc_in", []) or [])
    if name in cur and quiet: return
    cur.add(name); state.put("loc_in", sorted(cur)); log.info("Ort betreten: %s", name)
    from jarvis.integrations import presence
    due = presence.take_region(name, "enter")
    if due:
        from jarvis.core import notify; notify.text(f"📍 Du bist bei {name}, Boss. Du wolltest daran denken: " + "; ".join(x["text"] for x in due) + ".")

def _leave(name: str):
    cur = set(state.get("loc_in", []) or []); cur.discard(name); state.put("loc_in", sorted(cur)); log.info("Ort verlassen: %s", name)
    from jarvis.integrations import presence
    due = presence.take_region(name, "leave")
    if due:
        from jarvis.core import notify; notify.text(f"🚶 Du hast {name} verlassen, Boss. Du wolltest daran denken: " + "; ".join(x["text"] for x in due) + ".")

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
    if not last: return "Deinen Standort habe ich gerade nicht, Boss. Läuft OwnTracks mit VPN?"
    inr = state.get("loc_in", []) or []
    e = eta_home(); where = f"bei {', '.join(inr)}" if inr else "unterwegs"
    try:
        from jarvis.integrations import presence
        if presence.is_home(): return "Du bist zu Hause, Boss."
    except Exception: pass
    if not e: return f"Du bist {where}, Boss (Stand {_ago(last[2])}). Wo Zuhause ist, weiß ich noch nicht: leg in OwnTracks einen Ort „Zuhause“ an."
    d, mins = e; km = f"{d / 1000:.1f}".replace(".", ",") + " Kilometer" if d >= 1000 else f"{round(d, -1):.0f} Meter"
    if kind == "eta":
        return (f"Wenn du so weitermachst, bist du in etwa {mins} Minuten zu Hause, Boss. Noch {km}." if mins else f"Du bist {km} von zu Hause weg und gerade nicht auf dem Heimweg, Boss (Stand {_ago(last[2])}).")
    return f"Du bist {where}, etwa {km} von zu Hause (Stand {_ago(last[2])})" + (f", in rund {mins} Minuten daheim." if mins else ".")
