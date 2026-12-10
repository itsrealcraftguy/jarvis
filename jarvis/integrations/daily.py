"""Alltag ohne Fragen:
- Losgeh-Assistent: Termine mit Ort -> MVV-Verbindung live -> "in 15 Min los" und "jetzt los" (mit Verspaetung, Regen-Hinweis)
- Abend-Vorschau 21:00: morgen Schule (1. Stunde), Proben, Hausaufgaben, Termine, Wetter
- Routinen: "Gute Nacht", "Guten Morgen", "Ich geh los\""""
import datetime as dt, logging, re, time, zoneinfo
from jarvis.core import state
log = logging.getLogger("jarvis.daily"); TZ = zoneinfo.ZoneInfo("Europe/Berlin")
WD = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]

def _hm(d: dt.datetime) -> str: return f"{d.hour}:{d.minute:02d}"

def _rain_hint(offset: int = 0) -> str:
    try:
        from jarvis.integrations import briefing
        w = briefing.weather_day(offset); m = re.search(r"Regenwahrscheinlichkeit (\d+)", w)
        if m and int(m.group(1)) >= 50: return " Es soll regnen, nimm 'ne Jacke oder einen Schirm mit."
        t = re.search(r"zwischen (-?\d+)", w)
        if t and int(t.group(1)) <= 2: return " Draußen ist es richtig kalt, ziehen Sie sich warm an."
    except Exception: pass
    return ""

def _dest_for(ev: dict) -> str | None:
    """Ziel eines Termins: Ort-Feld oder ein gespeicherter Ort im Titel."""
    if ev.get("location"): return ev["location"]
    from jarvis.integrations import location
    t = (ev.get("title") or "").lower()
    for name in location.regions():
        if name.lower() in t and name.lower() not in ("zuhause",): return name
    return None

def leave_check() -> list[str]:
    """Alle 5 Min (6-22 Uhr): Termine in den naechsten 4 h mit Ort -> wann los? Meldungen 15 Min vorher und zur Losgehzeit."""
    from jarvis.integrations import google, transit, location
    now = dt.datetime.now(TZ)
    if not (6 <= now.hour < 22): return []
    try: evs = google.events(now, now + dt.timedelta(hours=4))
    except Exception as e: log.warning("leave: kalender %s", str(e)[:80]); return []
    done = state.get("leave_notified", {}) or {}; out = []
    for ev in evs:
        if ev.get("allday"): continue
        dest = _dest_for(ev)
        if not dest: continue
        start = dt.datetime.fromisoformat(ev["start"]).astimezone(TZ)
        if start <= now: continue
        try:
            here = location.home()
            from jarvis.integrations import presence
            origin = "zuhause" if (presence.status() or {}).get("home") is not False else "hier"
            leave, txt = transit.leave_time(dest, start, origin)
        except Exception as e: log.warning("leave: route %s", str(e)[:80]); continue
        if not leave: continue
        mins = (leave - now).total_seconds() / 60; key = ev["id"] + start.isoformat(); stage = done.get(key, 0)
        steps = txt.split(". ", 1)[1] if ". " in txt else ""
        if stage < 1 and 0 < mins <= 17:
            out.append(f"🚶 In {round(mins)} Minuten müssen Sie los zu „{ev['title']}“ (los um {_hm(leave)}). {steps}{_rain_hint()}"); done[key] = 1
        elif stage < 2 and -3 <= mins <= 1:
            out.append(f"🚶 Jetzt los zu „{ev['title']}“! {steps}"); done[key] = 2
    state.put("leave_notified", {k: v for k, v in list(done.items())[-60:]})
    return out

def evening_preview() -> str:
    from jarvis.integrations import schedule, schoolhelp, google, briefing
    tm = dt.date.today() + dt.timedelta(days=1); p = [f"🌙 Morgen ({WD[tm.weekday()]}):"]
    try:
        tt = schedule.timetable_text(tm)
        if "keine Stunden" in tt or "fällt der gesamte" in tt: p.append("keine Schule." if "keine Stunden" in tt else "der ganze Unterricht fällt aus! 🎉")
        else:
            first = tt.split(": ", 1)[1].split("; ")[0]; p.append(f"Schule, zuerst {first}.")
    except Exception: pass
    try:
        hw = [n for d, n in schoolhelp.homework_items() if d == tm]
        if hw: p.append("Hausaufgaben für morgen: " + "; ".join(hw[:3]) + ".")
        ex = schoolhelp.exam_items(2)
        if ex: p.append("Proben bald: " + "; ".join(f"{schedule.spoken_date(d)} {n}" for d, n in ex[:3]) + ".")
    except Exception: pass
    try:
        evs = google.day_events(tm)
        if evs: p.append("Termine: " + google.speak_events(evs) + ".")
    except Exception: pass
    try:
        w = briefing.weather_day(1)
        if w: p.append("Wetter: " + re.split(r"(?<=\.)\s", w)[0])
    except Exception: pass
    try:
        from jarvis.core import scheduler
        al = [j.next_run_time for j in scheduler.sched.get_jobs() if j.func is scheduler.fire and j.args[1] == "wecker" and j.next_run_time.date() == tm]
        p.append(f"Ihr Wecker klingelt um {_hm(min(al))}." if al else "Für morgen ist kein Wecker gestellt.")
    except Exception: pass
    return " ".join(p)

def routine(name: str) -> list[str]:
    """-> Liste von Jarvis-Saetzen, die nacheinander ausgefuehrt werden (eingebaute Befehle) + Zusatztext."""
    if name == "nacht": return ["licht aus", "musik pause", "__preview_short"]
    if name == "morgen": return ["__briefing"]
    if name == "los": return ["wann fährt die nächste s-bahn", "__rain", "__shoplist"]
    return []
