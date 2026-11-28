"""Stundenplan, Proben/Tests, Termine und Hausaufgaben fuer beliebige Daten (EduPage + Google Kalender), gesprochen formuliert."""
import datetime as dt, re, zoneinfo
import dateparser
from jarvis.integrations import edupage
TZ = zoneinfo.ZoneInfo("Europe/Berlin")
WD = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MON = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
ORD = {1: "ersten", 2: "zweiten", 3: "dritten", 4: "vierten", 5: "fünften", 6: "sechsten", 7: "siebten", 8: "achten", 9: "neunten", 10: "zehnten"}
EXAM = re.compile(r"probe|schulaufgabe|test\b|\bex\b|exen|klausur|arbeit|leistungsnachweis|kurzarbeit|stegreif|referat|präsentation|abgabe|prüfung|vokabeltest", re.I)

def spoken_date(d: dt.date) -> str:
    return f"{WD[d.weekday()]}, der {d.day}. {MON[d.month-1]}" + (f" {d.year}" if d.year != dt.date.today().year else "")
def spoken_time(t: dt.time) -> str:
    return f"{t.hour} Uhr" + (f" {t.minute}" if t.minute else "")

def parse_date(text: str, base: dt.date | None = None) -> dt.date | None:
    """'20.1.27', '20. Januar', 'am Mittwoch', 'übermorgen', 'nächsten Montag', 'in 3 Tagen' -> Datum."""
    base = base or dt.date.today(); t = text.lower()
    if re.search(r"übermorgen", t): return base + dt.timedelta(days=2)
    if re.search(r"\bmorgen\b", t): return base + dt.timedelta(days=1)
    if re.search(r"\bheute\b", t): return base
    if re.search(r"gestern", t): return base - dt.timedelta(days=1)
    m = re.search(r"in (\d+|einer|zwei|drei|vier|fünf|sechs|sieben|zehn)\s+(tag|tagen|woche|wochen)", t)
    if m:
        n = {"einer": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "zehn": 10}.get(m.group(1)) or int(m.group(1)); return base + dt.timedelta(days=n * (7 if m.group(2).startswith("woche") else 1))
    m = re.search(r"(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{2,4})?", t)
    if m:
        y = int(m.group(3)) if m.group(3) else base.year; y += 2000 if y < 100 else 0
        try:
            d = dt.date(y, int(m.group(2)), int(m.group(1)))
            return d if m.group(3) or d >= base else dt.date(y + 1, d.month, d.day)
        except ValueError: pass
    m = re.search(r"(\d{1,2})\.?\s*(januar|februar|märz|maerz|april|mai|juni|juli|august|september|oktober|november|dezember)(?:\s+(\d{4}))?", t)
    if m:
        mon = (MON + ["Maerz"])[0:12].index("März") if False else {"januar": 1, "februar": 2, "märz": 3, "maerz": 3, "april": 4, "mai": 5, "juni": 6, "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12}[m.group(2)]
        y = int(m.group(3)) if m.group(3) else base.year
        try:
            d = dt.date(y, mon, int(m.group(1))); return d if m.group(3) or d >= base else dt.date(y + 1, mon, d.day)
        except ValueError: pass
    m = re.search(r"(nächsten?|kommenden?|diesen|am)?\s*(montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)", t)
    if m:
        wd = ["montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"].index(m.group(2)); delta = (wd - base.weekday()) % 7
        if delta == 0 and m.group(1) and m.group(1).startswith(("nächst", "kommend")): delta = 7
        return base + dt.timedelta(days=delta)
    d = dateparser.parse(text, languages=["de"], settings={"PREFER_DATES_FROM": "future"}); return d.date() if d else None

def timetable_text(day: dt.date) -> str:
    tt = edupage.client().get_my_timetable(day); ls = [l for l in (tt.lessons if tt else [])]
    reg = [l for l in ls if not l.is_event and l.period is not None]; ev = [l for l in ls if l.is_event]
    head = spoken_date(day)
    if not reg:
        names = [n for d, n, typ in _edu_events(400) if d == day]
        try: names += [n for d, n, t in _gcal_events(day, day, skip_holidays=False)]
        except Exception: pass
        extra = f" Eingetragen ist: {', '.join(dict.fromkeys(names))}." if names else ""
        return f"Am {head} sind in EduPage keine Stunden eingetragen, vermutlich schulfrei oder Ferien.{extra}"
    if all(l.is_cancelled for l in reg): return f"Am {head} fällt der gesamte Unterricht aus."
    byp = {}
    for l in sorted(reg, key=lambda l: l.period): byp.setdefault(l.period, []).append(l)
    rows = []                                       # (periode, anzeigename, lehrer, ausfall, overlay)
    for per, group in sorted(byp.items()):
        ov = [l for l in group if getattr(l, "curriculum", None)]; base = [l for l in group if not getattr(l, "curriculum", None)]
        if ov: rows.append((per, ov[0].curriculum.strip(), "", False, True))
        else:
            l = (base or group)[0]; rows.append((per, l.subject.name if l.subject else "Unterricht", l.teachers[0].name.split()[-1] if l.teachers else "", l.is_cancelled, False))
    parts = []; i = 0
    while i < len(rows):
        per, name, teacher, canc, ovl = rows[i]; j = i
        while j + 1 < len(rows) and rows[j + 1][1] == name and rows[j + 1][3] == canc and rows[j + 1][0] == rows[j][0] + 1: j += 1
        span = ORD.get(per, str(per)) if j == i else (f"{ORD.get(per, str(per))} bis {ORD.get(rows[j][0], str(rows[j][0]))}" if rows[j][0] - per > 1 else f"{ORD.get(per, str(per))} und {ORD.get(rows[j][0], str(rows[j][0]))}")
        parts.append((f"Veranstaltung {name}" if ovl else name + (f" bei {teacher}" if teacher else "")) + f" in der {span} Stunde" + (" fällt aus" if canc else "")); i = j + 1
    reg = [l for l in reg if not getattr(l, "curriculum", None)] or reg
    first = next((l.start_time for l in reg if l.start_time), None); last = next((l.end_time for l in reversed(reg) if l.end_time), None)
    out = f"Am {head}: " + "; ".join(parts) + "."
    if first and last: out += f" Los geht es um {spoken_time(first)}, Schluss ist um {spoken_time(last)}."
    for e in ev:
        if e.start_time and e.start_time.hour > 0: out += f" Abends gibt es einen Termin um {spoken_time(e.start_time)}."
    return out

def _edu_events(days_ahead=150):
    """Termine/Proben aus der EduPage-Timeline: [(date, name, typ)]"""
    out = []
    try: notes = edupage.client().get_notifications()
    except Exception: return out
    for x in notes:
        if not str(x.event_type).endswith(".EVENT"): continue
        m = re.search(r"Udalosť:\s*(.*?)\s*-\s*(\d{2})\.(\d{2})\.(\d{4})", x.text or "")
        if not m: continue
        ad = x.additional_data if isinstance(x.additional_data, dict) else {}
        try: d = dt.date(int(m.group(4)), int(m.group(3)), int(m.group(2)))
        except ValueError: continue
        nm = m.group(1) or ad.get("name", "") or {"parentsevening": "Elternabend", "trip": "Ausflug"}.get(ad.get("typ", ""), "Termin")
        if dt.date.today() <= d <= dt.date.today() + dt.timedelta(days=days_ahead): out.append((d, nm, ad.get("typ", "")))
    return sorted(set(out))

_GC = {"list": (0.0, None), "ev": {}}
GCAL_TTL = 30            # Sekunden: eine Antwort fragt oft mehrfach denselben Zeitraum ab
def gcal_clear(): _GC["ev"].clear()
def _gcal_events(a: dt.date, b: dt.date, skip_holidays=True):
    """Alle Kalender in EINER Batch-Anfrage (vorher ein Aufruf je Kalender, ~0,65 s pro Stueck), kurz zwischengespeichert."""
    import time
    key = (a, b, skip_holidays); hit = _GC["ev"].get(key)
    if hit and time.time() - hit[0] < GCAL_TTL: return list(hit[1])
    from jarvis.integrations import google
    c = google.cal(); t0, cals = _GC["list"]
    if not cals or time.time() - t0 > 600: cals = c.calendarList().list().execute()["items"]; _GC["list"] = (time.time(), cals)
    cals = [x for x in cals if not (skip_holidays and "Feiertage" in x["summary"])]
    got, errs = {}, []
    def cb(rid, resp, exc):
        if exc is not None: errs.append(exc)
        else: got[rid] = resp.get("items", [])
    batch = c.new_batch_http_request(callback=cb)
    for n, cal in enumerate(cals):
        batch.add(c.events().list(calendarId=cal["id"], timeMin=dt.datetime.combine(a, dt.time.min, TZ).isoformat(), timeMax=dt.datetime.combine(b, dt.time.max, TZ).isoformat(), singleEvents=True, orderBy="startTime", maxResults=60), request_id=str(n))
    batch.execute()
    if errs and not got: raise errs[0]
    out = []
    for n in sorted(got, key=int):
        for e in got[n]:
            st = e["start"].get("dateTime") or e["start"].get("date"); d = dt.date.fromisoformat(st[:10]); tm = None if "dateTime" not in e["start"] else dt.datetime.fromisoformat(st).time()
            out.append((d, e.get("summary", "(ohne Titel)"), tm))
    out = sorted(out, key=lambda x: (x[0], x[2] or dt.time.min))
    if not errs: _GC["ev"][key] = (time.time(), out)
    return list(out)

def month_range(t: str, base: dt.date | None = None):
    base = base or dt.date.today()
    names = {"januar": 1, "februar": 2, "märz": 3, "april": 4, "mai": 5, "juni": 6, "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12}
    for n, m in names.items():
        if n in t.lower():
            y = base.year + (1 if m < base.month else 0); a = dt.date(y, m, 1); return a, (a.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    if re.search(r"nächsten monat", t.lower()): a = (base.replace(day=28) + dt.timedelta(days=4)).replace(day=1); return a, (a.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    if re.search(r"(diesen|im aktuellen) monat", t.lower()): a = base.replace(day=1); return a, (a.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return None

def exams_text(days=240) -> str:
    items = [(d, n) for d, n, typ in _edu_events(days) if EXAM.search(n) or typ in ("test", "exam", "ctest")]
    try: items += [(d, n) for d, n, t in _gcal_events(dt.date.today(), dt.date.today() + dt.timedelta(days=days)) if EXAM.search(n)]
    except Exception: pass
    items = sorted(set(items))
    if not items: return "Aktuell ist in EduPage und im Kalender keine Probe und kein Test eingetragen, Boss. Sobald eine eingetragen wird, sage ich dir Bescheid."
    return "Das steht an: " + "; ".join(f"{spoken_date(d)}: {n}" for d, n in items[:6]) + "."

def appointments_text(a: dt.date, b: dt.date) -> str:
    items = [(d, n, None) for d, n, typ in _edu_events(400) if a <= d <= b]
    try: items += _gcal_events(a, b)
    except Exception: pass
    items = sorted(set(items), key=lambda x: (x[0], x[2] or dt.time.min))
    label = spoken_date(a) if a == b else f"vom {a.day}. {MON[a.month-1]} bis {b.day}. {MON[b.month-1]}"
    if not items: return f"Für {label} stehen keine Termine an, Boss."
    return (label[0].upper() + label[1:] if a != b else label) + ": " + "; ".join(f"{spoken_date(d) if a != b else ''}{' ' if a != b else ''}{(spoken_time(t) + ' ') if t else ''}{n}".strip() for d, n, t in items[:8]) + "."

def homework_text() -> str:
    items = []
    for ev in edupage.client().get_notifications():
        if str(ev.event_type).endswith(".HOMEWORK") and isinstance(ev.additional_data, dict):
            due = ev.additional_data.get("date")
            try: d = dt.date.fromisoformat(due)
            except Exception: continue
            if d >= dt.date.today(): items.append((d, ev.text))
    items.sort()
    if not items: return "Es sind keine offenen Hausaufgaben eingetragen, Boss."
    return "Offene Hausaufgaben: " + "; ".join(f"bis {spoken_date(d)}: {t}" for d, t in items[:6]) + "."


def parse_new_event(text: str):
    """'stell mir nen Termin um 14 Uhr morgen' -> (titel, datetime, False); 'schreib Samstag Max Geburtstag in den Kalender' / '0 Uhr' -> (titel, date, True = ganztaegig). None, wenn weder Datum noch Uhrzeit."""
    t = text.lower().strip()
    t = re.sub(r"(\d{1,2})\s*uhr\s*(\d{1,2})\b", r"\1:\2", t)
    now = dt.datetime.now(TZ); h = mi = None; rest = t
    m = re.search(r"halb\s+(\d{1,2})\b", t)
    if m: h, mi = (int(m.group(1)) - 1) % 24, 30; rest = t.replace(m.group(0), " ")
    else:
        m = re.search(r"\b(\d{1,2}):(\d{2})\b", t) or re.search(r"\b(\d{1,2})()\s*uhr\b", t) or re.search(r"\b(mitternacht)()\b", t)
        if m: h, mi = (0 if m.group(1) == "mitternacht" else int(m.group(1))), int(m.group(2) or 0); rest = t.replace(m.group(0), " ")
    if h is not None and (h > 23 or mi > 59): return None
    d = parse_date(rest)
    allday = h is None or (h == 0 and mi == 0)          # ohne Uhrzeit oder "0 Uhr" -> ganztaegig (z. B. Geburtstag)
    if allday and d is None: return None
    if not allday and 1 <= h <= 6 and not re.search(r"früh|nachts|morgens|uhr nachts", t): h += 12      # 'halb 4' / '3 Uhr' meint nachmittags
    if d is None: d = now.date() if dt.time(h, mi) > now.time() else now.date() + dt.timedelta(days=1)
    when = d if allday else dt.datetime.combine(d, dt.time(h, mi), TZ)
    if not allday and when < now and re.search(r"montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag", t): when += dt.timedelta(days=7)      # Wochentag heute, Uhrzeit vorbei -> naechste Woche
    junk = r"\b(kannst|könntest|würdest|du|bitte|mir|mal|meinen?|meine|meinem|in|ins|den|dem|im|ein|einen?|nen|neuen?|termin|kalender|eintrag\w*|stell\w*|trag\w*|leg\w*|erstell\w*|mach\w*|plan\w*|setz\w*|schreib\w*|speicher\w*|um|am|heute|morgen|übermorgen|uhr|und|noch|ganztägig|ganztags|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|früh|abend|nachmittag|vormittag|nächste[nrs]?|diese[nrs]?|woche|januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember)\b|[\d.:]+|\?"
    title = re.sub(r"\s+", " ", re.sub(junk, " ", rest)).strip(" ,.-")
    small = {"mit", "zum", "zur", "für", "und", "bei", "von", "im", "am"}
    title = " ".join(w if w in small and i else w[:1].upper() + w[1:] for i, w in enumerate(title.split()))
    return (title or "Termin"), when, allday
