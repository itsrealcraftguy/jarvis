"""EduPage (Schueler-Login): Ausfall/Vertretung, Hausaufgaben, Tests/Termine, Noten. Diff gegen gespeicherten Stand."""
import datetime as dt, json, os, re, threading
from edupage_api import Edupage
from jarvis.core.config import DATA
SEEN = DATA / "edupage_seen.json"; _e = None; _lock = threading.Lock()
SCHOOL = os.environ.get("EDUPAGE_SCHOOL", "deineschule")   # Subdomain: <name>.edupage.org
WD = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]

def client() -> Edupage:
    global _e
    with _lock:
        if _e is None:
            _e = Edupage(); _e.login(os.environ["EDUPAGE_USER"], os.environ["EDUPAGE_PASSWORD"], SCHOOL)
        return _e
def reset():
    global _e; _e = None

def day_status(day: dt.date) -> dict:
    """Wie viele Stunden fallen aus, gibt es ganztaegige Termine?"""
    tt = client().get_my_timetable(day)
    ls = tt.lessons if tt else []
    cancelled = [l for l in ls if l.is_cancelled and not l.is_event]
    regular = [l for l in ls if not l.is_event]
    allday = [l for l in ls if l.is_event]
    return {"date": day, "lessons": len(regular), "cancelled": len(cancelled), "events": len(allday), "all_cancelled": bool(regular) and len(cancelled) == len(regular)}

def _loadseen() -> set:
    try: return set(json.loads(SEEN.read_text()))
    except Exception: return set()

def poll() -> list[dict]:
    """Neue Hinweise seit dem letzten Lauf: [{kind, text, day, key}]. kind: ausfall|vertretung|hausaufgabe|termin|note"""
    e = client(); seen = _loadseen(); out = []; today = dt.date.today()
    for off in range(0, 4):
        day = today + dt.timedelta(days=off)
        if day.weekday() >= 5: continue
        try: s = day_status(day)
        except Exception: continue
        key = f"ausfall:{day}:{s['cancelled']}/{s['lessons']}"
        if s["cancelled"] and key not in seen:
            txt = f"{WD[day.weekday()]}: alle {s['lessons']} Stunden fallen aus" if s["all_cancelled"] else f"{WD[day.weekday()]}: {s['cancelled']} von {s['lessons']} Stunden fallen aus"
            out.append({"kind": "ausfall", "text": txt, "day": day, "key": key})
    try: out += [c for c in timetable_changes() if c["key"] not in seen]
    except Exception: pass
    for ev in e.get_notifications():
        key = f"ev:{ev.event_id}"; t = str(ev.event_type)
        if key in seen or not ev.timestamp: continue
        if (dt.datetime.now() - ev.timestamp.replace(tzinfo=None)).days > 7: continue
        ad = ev.additional_data if isinstance(ev.additional_data, dict) else {}
        if t.endswith(".HOMEWORK"):
            due = ad.get("date"); out.append({"kind": "hausaufgabe", "text": f"Neue Hausaufgabe: {ev.text}" + (f", fällig {due}" if due else ""), "day": dt.date.fromisoformat(due) if due else None, "key": key})
        elif t.endswith(".SUBSTITUTION"):
            out.append({"kind": "vertretung", "text": "Neue Vertretung veröffentlicht", "day": None, "key": key})
        elif t.endswith(".EVENT") and re.search(r"test|klausur|schulaufgabe|ex\b|arbeit|probe|leistungsnachweis|kurztest|stegreif|referat|prüfung", f"{ev.text}", re.I):
            out.append({"kind": "termin", "text": f"Neuer Eintrag: {ev.text}", "day": None, "key": key})
    return out

def _snap(day: dt.date):
    tt = client().get_my_timetable(day); rows = {}
    for l in (tt.lessons if tt else []):
        if l.is_event or l.period is None: continue
        name = (getattr(l, "curriculum", None) or (l.subject.name if l.subject else "?")).strip()
        rows.setdefault(l.period, []).append(("*" if getattr(l, "curriculum", None) else "") + name + ("|AUSFALL" if l.is_cancelled else ""))
    return {str(k): sorted(v) for k, v in rows.items()}
def timetable_changes() -> list[dict]:
    """Aenderungen des Stundenplans der naechsten 3 Schultage gegen den zuletzt gesehenen Stand (erste Sicht = nur merken)."""
    f = DATA / "tt_snap.json"
    try: old = json.loads(f.read_text())
    except Exception: old = {}
    new = {}; out = []; today = dt.date.today(); days = [today + dt.timedelta(days=i) for i in range(0, 5) if (today + dt.timedelta(days=i)).weekday() < 5][:3]
    for d in days:
        try: new[d.isoformat()] = _snap(d)
        except Exception: continue
        o = old.get(d.isoformat())
        if o is None: continue
        for per in sorted(set(o) | set(new[d.isoformat()]), key=int):
            a, b = o.get(per), new[d.isoformat()].get(per)
            if a != b:
                nm = lambda v: ", ".join(x.replace("*", "").replace("|AUSFALL", " (fällt aus)") for x in v) if v else "nichts"
                out.append({"kind": "aenderung", "text": f"{WD[d.weekday()]}, {per}. Stunde: jetzt {nm(b)} statt {nm(a)}", "day": d, "key": f"chg:{d}:{per}:{b}"})
    old.update({k: v for k, v in new.items()}); f.write_text(json.dumps({k: v for k, v in old.items() if k >= (today - dt.timedelta(days=1)).isoformat()}))
    return out

def mark_seen(items: list[dict]):
    s = _loadseen(); s.update(i["key"] for i in items); SEEN.write_text(json.dumps(sorted(s)[-2000:]))

def summary_for(day: dt.date) -> str:
    s = day_status(day); n = WD[day.weekday()]
    if s["all_cancelled"]: return f"{n} fällt der gesamte Unterricht aus."
    if s["cancelled"]: return f"{n}: {s['cancelled']} von {s['lessons']} Stunden fallen aus."
    if not s["lessons"]: return f"{n} sind laut EduPage keine Stunden hinterlegt."
    return f"{n}: {s['lessons']} Stunden, kein Ausfall."
