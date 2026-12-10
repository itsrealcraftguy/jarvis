"""Bus & Bahn (MVV/MVG-Livedaten, kostenlos, ohne Schluessel):
- Abfahrten: "wann fährt die nächste S-Bahn", "Abfahrten ab Kirche", "nächster Bus"
- Verbindung: "wie komm ich zu Oma und Opa", "Verbindung nach Marienplatz"
- Losgehen: "wann muss ich los zu Oma und Opa, ich will um 15 Uhr da sein" (+ Erinnerung)
Gesendet werden nur Haltestellen-/Ortsnamen bzw. die Koordinaten des gespeicherten Startorts."""
import datetime as dt, logging, re, time, zoneinfo
import httpx
from jarvis.core import state
log = logging.getLogger("jarvis.transit")
B = "https://www.mvg.de/api/bgw-pt/v3"; TZ = zoneinfo.ZoneInfo("Europe/Berlin")
TT = "SCHIFF,RUFTAXI,BAHN,UBAHN,TRAM,SBAHN,BUS,REGIONAL_BUS"
KIND = {"SBAHN": "S-Bahn", "UBAHN": "U-Bahn", "BUS": "Bus", "REGIONAL_BUS": "Bus", "TRAM": "Tram", "BAHN": "Zug"}

def _get(path, **p):
    r = httpx.get(B + path, params=p, timeout=12, headers={"Accept": "application/json"}); r.raise_for_status(); return r.json()

def _hm(ms_or_iso) -> str:
    if isinstance(ms_or_iso, (int, float)): t = dt.datetime.fromtimestamp(ms_or_iso / 1000, TZ)
    else: t = dt.datetime.fromisoformat(ms_or_iso).astimezone(TZ)
    return f"{t.hour}:{t.minute:02d}"

def _dt(iso: str) -> dt.datetime: return dt.datetime.fromisoformat(iso).astimezone(TZ)

def find_station(q: str, want: str = "") -> dict | None:
    """Haltestelle per Name; bevorzugt eine mit dem gewuenschten Verkehrsmittel (z. B. SBAHN)."""
    L = [x for x in _get("/locations", query=q, locationTypes="STATION") if x.get("globalId")]
    try: here = (home_station("") or {}).get("place", "")
    except Exception: here = ""
    if here and not any(here.lower() in (x.get("place") or "").lower() for x in L):          # "Kirche" -> erst im eigenen Ort suchen
        try: L = [x for x in _get("/locations", query=f"{here}, {q}", locationTypes="STATION") if x.get("globalId")] + L
        except Exception: pass
    L = sorted(L, key=lambda x: ((want not in (x.get("transportTypes") or [])) if want else 0, (here.lower() not in (x.get("place") or "").lower()) if here else 0))
    return L[0] if L else None

def home_station(want: str = "SBAHN") -> dict | None:
    """Naechste Haltestelle (S-Bahn bevorzugt) zum gespeicherten Zuhause, gecacht."""
    key = f"transit_home_{want or 'any'}"; c = state.get(key)
    if c and time.time() - c.get("t", 0) < 30 * 86400: return c["s"]
    from jarvis.integrations import location
    h = location.home()
    if not h: return None
    near = _get("/stations/nearby", latitude=h[0], longitude=h[1])
    pick = next((x for x in near if want in (x.get("transportTypes") or [])), None) if want else (near[0] if near else None)
    if not pick and want:                                   # S-Bahnhof nicht im Umkreis -> ueber den Ortsnamen suchen
        place = (near[0].get("place") if near else "") or ""
        pick = find_station(place, want) if place else None
    if pick:
        s = {"globalId": pick["globalId"], "name": pick["name"], "place": pick.get("place", "")}
        state.put(key, {"t": time.time(), "s": s}); return s
    return None

def departures_text(stop: str = "", kind: str = "", n: int = 4) -> str:
    want = {"s-bahn": "SBAHN", "sbahn": "SBAHN", "bus": "BUS", "zug": "SBAHN", "bahn": "SBAHN", "u-bahn": "UBAHN", "tram": "TRAM"}.get(kind, "")
    st = find_station(stop, want) if stop else home_station(want or "SBAHN")
    if not st: return "Ich finde die Haltestelle nicht, Chef."
    deps = _get("/departures", globalId=st["globalId"], limit=20)
    if want: deps = [d for d in deps if d.get("transportType") == want or (want == "BUS" and d.get("transportType") == "REGIONAL_BUS")]
    now = time.time() * 1000
    deps = [d for d in deps if (d.get("realtimeDepartureTime") or d["plannedDepartureTime"]) >= now - 30000][:n]
    if not deps: return f"Ab {st['name']} fährt gerade nichts{' mit ' + KIND.get(want, '') if want else ''}."
    out = []
    for d in deps:
        t = d.get("realtimeDepartureTime") or d["plannedDepartureTime"]; mins = max(0, round((t - now) / 60000))
        s = f"{d['label']} nach {d['destination']} " + ("jetzt" if mins == 0 else "in 1 Minute" if mins == 1 else f"in {mins} Minuten" if mins < 30 else f"um {_hm(t)}")
        if d.get("cancelled"): s += " (fällt aus!)"
        elif d.get("delayInMinutes"): s += f" ({d['delayInMinutes']} Minute{'n' if d['delayInMinutes'] != 1 else ''} später)"
        if d.get("platform") and d.get("transportType") == "SBAHN": s += f", Gleis {d['platform']}"
        out.append(s)
    return f"Ab {st['name']}: " + "; ".join(out) + "."

def _point(name: str):
    """Ort -> {'lat','lon','label'} oder {'station': globalId,...}. Gespeicherte Orte zuerst."""
    from jarvis.integrations import location
    n = name.strip().lower()
    if n in ("hier", "von hier", "mir", "meinem standort"):
        last = state.get("loc_last")
        if last and time.time() - last[2] < 1800: return {"lat": last[0], "lon": last[1], "label": "deinem Standort"}
        n = "zuhause"
    if n in ("zuhause", "zu hause", "daheim", "nach hause", "heim", "home"):
        h = location.home(); return {"lat": h[0], "lon": h[1], "label": "zuhause"} if h else None
    for k, v in location.regions().items():
        if k.lower() == n or k.lower() in n or n in k.lower(): return {"lat": v["lat"], "lon": v["lon"], "label": k}
    L = _get("/locations", query=name)
    if not L: return None
    x = L[0]
    if x.get("globalId"): return {"station": x["globalId"], "label": x.get("name", name)}
    return {"lat": x["latitude"], "lon": x["longitude"], "label": x.get("name") or name}

def _route(a: dict, b: dict, when: dt.datetime, arrive: bool):
    p = {"routingDateTime": when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "routingDateTimeIsArrival": "true" if arrive else "false", "transportTypes": TT}
    for pre, x in (("origin", a), ("destination", b)):
        if "station" in x: p[pre + "StationGlobalId"] = x["station"]
        else: p[pre + "Latitude"] = x["lat"]; p[pre + "Longitude"] = x["lon"]
    R = _get("/routes", **p)
    if not R: return None
    if arrive:                                     # spaeteste Verbindung, die noch rechtzeitig ankommt
        ok = [c for c in R if _dt(c["parts"][-1]["to"]["plannedDeparture"]) <= when + dt.timedelta(minutes=1)]
        return max(ok or R, key=lambda c: _dt(c["parts"][0]["from"]["plannedDeparture"]))
    return R[0]

def _describe(c: dict, a_label: str, b_label: str) -> tuple[str, dt.datetime, dt.datetime]:
    P = c["parts"]; start = _dt(P[0]["from"]["plannedDeparture"]); end = _dt(P[-1]["to"]["plannedDeparture"])
    steps = []
    for pt in P:
        ln = pt.get("line") or {}; tt = ln.get("transportType")
        if tt == "PEDESTRIAN":
            m = round((_dt(pt["to"]["plannedDeparture"]) - _dt(pt["from"]["plannedDeparture"])).total_seconds() / 60)
            if m >= 2: steps.append(f"{m} Minuten zu Fuß" + (f" zur Haltestelle {pt['to']['name']}" if pt is P[0] else ""))
        else:
            dl = pt["from"].get("departureDelayInMinutes")
            steps.append(f"{ln.get('label', '')} um {_hm(pt['from']['plannedDeparture'])}" + (f" (+{dl})" if dl else "") + f" bis {pt['to']['name']}")
    return "; ".join(steps), start, end

def route_text(dest: str, origin: str = "zuhause", at: dt.datetime | None = None, arrive: bool = False) -> str:
    a, b = _point(origin), _point(dest)
    if not a: return "Ich weiß gerade nicht, wo Sie losfahren, Chef."
    if not b: return f"Ich finde „{dest}“ nicht, Chef."
    c = _route(a, b, at or dt.datetime.now(TZ), arrive)
    if not c: return f"Ich finde keine Verbindung nach {b['label']}, Chef."
    steps, start, end = _describe(c, a["label"], b["label"]); dur = round((end - start).total_seconds() / 60)
    return f"Nach {b['label']}: los um {start.hour}:{start.minute:02d}, an um {end.hour}:{end.minute:02d} ({dur} Minuten). {steps}."

def leave_time(dest: str, arrive_at: dt.datetime, origin: str = "zuhause"):
    """-> (losgehzeit, text) fuer eine Ankunft bis arrive_at."""
    a, b = _point(origin), _point(dest)
    if not a or not b: return None, f"Ich finde „{dest}“ nicht, Chef."
    c = _route(a, b, arrive_at, True)
    if not c: return None, f"Ich finde keine Verbindung nach {b['label']}, Chef."
    steps, start, end = _describe(c, a["label"], b["label"])
    return start, f"Um rechtzeitig um {arrive_at.hour}:{arrive_at.minute:02d} bei {b['label']} zu sein, müssen Sie um {start.hour}:{start.minute:02d} los (an {end.hour}:{end.minute:02d}). {steps}."

def parse(t: str):
    """Router-Hilfe -> ('dep', stop, kind) | ('route', dest, origin) | ('leave', dest, hh, mm, remind) | None"""
    m = re.search(r"wann muss ich (?:los|losgehen|losfahren|aufbrechen)\s*,?\s*(?:nach|zu|zur|zum|in die|ins)\s+(.+?)(?:\s*,?\s*(?:wenn|damit|weil|ich will|um)\b.*?(\d{1,2})(?:[:.](\d{2}))?\s*uhr.*)?$", t)
    if m: return ("leave", m.group(1).strip(" ,."), int(m.group(2)) if m.group(2) else None, int(m.group(3) or 0) if m.group(2) else 0, bool(re.search(r"erinner|sag (mir )?bescheid", t)))
    m = re.search(r"erinner\w* mich,?\s+wann ich (?:los|losgehen|losfahren) muss,?\s*(?:nach|zu|zur|zum)\s+(.+?)\s*(?:,|um|ich will|bis)\D*(\d{1,2})(?:[:.](\d{2}))?\s*uhr", t)
    if m: return ("leave", m.group(1).strip(" ,."), int(m.group(2)), int(m.group(3) or 0), True)
    m = re.search(r"(?:wie komm(?:e)? ich|verbindung|wie fahr(?:e)? ich|route mit (?:bus|bahn|öffis))\s+(?:von\s+(.+?)\s+)?(?:nach|zu|zur|zum|in die|ins)\s+(.+?)$", t)
    if m and not re.search(r"\b(auto|fahrrad|rad)\b", t): return ("route", m.group(2).strip(" ,.?"), (m.group(1) or "zuhause").strip())
    m = re.search(r"(?:zeig\w*\s+(?:mir\s+)?)?(?:den\s+)?weg\s+(?:von\s+(.+?)\s+)?(?:nach|zu|zur|zum|in die|ins)\s+(.+?)\??$", t)
    if m and not re.search(r"\b(auto|fahrrad|rad)\b", t): return ("route", m.group(2).strip(" ,.?"), (m.group(1) or "zuhause").strip())
    m = re.search(r"(?:wann|welche)\w*\s+(?:fährt|kommt|geht|fahren|kommen)\s+(?:die\s+|der\s+|mein\w*\s+)?(?:nächste\w*\s+)?(s-?bahn|bus|zug|bahn|u-?bahn|tram|s\s?\d+)(?:\s+(?:ab|von|in|an der)\s+(.+?))?$", t) \
        or re.search(r"(?:nächste\w*|abfahrt\w*)\s+(s-?bahn|bus|zug|bahn|u-?bahn|tram)?(?:\s*(?:ab|von|in|an der)\s+(.+?))?$", t)
    if m and re.search(r"s-?bahn|bus|zug|bahn|tram|abfahrt|s\s?\d", t):
        kind = (m.group(1) or "").replace(" ", "").lower()
        if re.fullmatch(r"s\d+", kind): kind = "s-bahn"
        return ("dep", (m.group(2) or "").strip(" ?."), kind)
    return None
