"""Schueler-Extras: Ferien-Countdown (Bayern, OpenHolidays), Noten-Tracker mit Schnitt, Lernmodus (Pomodoro) mit Lernzeit."""
import datetime as dt, re, time, zoneinfo
import httpx
from jarvis.core import state
TZ = zoneinfo.ZoneInfo("Europe/Berlin")
WD = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MON = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
def _d(d: dt.date) -> str: return f"{WD[d.weekday()]}, {d.day}. {MON[d.month - 1]}"

# ---------------- Ferien ----------------
def _fetch(kind: str) -> list[dict]:
    key = f"holi_{kind}"; c = state.get(key)
    if c and time.time() - c["t"] < 7 * 86400: return c["d"]
    t = dt.date.today()
    r = httpx.get(f"https://openholidaysapi.org/{kind}", params={"countryIsoCode": "DE", "subdivisionCode": "DE-BY", "languageIsoCode": "DE",
                  "validFrom": (t - dt.timedelta(days=30)).isoformat(), "validTo": (t + dt.timedelta(days=400)).isoformat()}, timeout=15)
    r.raise_for_status()
    d = [{"name": x["name"][0]["text"], "start": x["startDate"], "end": x["endDate"]} for x in r.json()]
    state.put(key, {"t": time.time(), "d": d}); return d

def holidays() -> list[dict]:
    return [x for x in _fetch("SchoolHolidays") if x["end"] >= dt.date.today().isoformat()]

def _free(d: dt.date, H, P) -> bool:
    s = d.isoformat()
    return d.weekday() >= 5 or any(h["start"] <= s <= h["end"] for h in H) or any(p["start"] <= s <= p["end"] for p in P)

def holidays_text(t: str) -> str:
    H = holidays(); P = _fetch("PublicHolidays"); today = dt.date.today()
    if not H: return "Ich finde gerade keine Ferientermine, Chef."
    now = next((h for h in H if h["start"] <= today.isoformat() <= h["end"]), None)
    want = None
    for k in ("weihnacht", "winter", "fasching", "ostern", "oster", "pfingst", "sommer", "herbst"):
        if k in t:
            want = next((h for h in H if k[:5] in h["name"].lower() and h["end"] >= today.isoformat() and h["end"] > h["start"]), None); break
    if now and not want:
        end = dt.date.fromisoformat(now["end"]); return f"Sie haben gerade {now['name']}, Chef, noch bis {_d(end)}. Genieß es."
    h = want or next((x for x in H if x["start"] > today.isoformat() and x["end"] > x["start"]), None)   # echte Ferien (mehrtaegig)
    if not h: return "Keine Ferien in Sicht, Chef."
    start = dt.date.fromisoformat(h["start"]); end = dt.date.fromisoformat(h["end"])
    days = (start - today).days
    school = sum(1 for i in range(days) if not _free(today + dt.timedelta(days=i), H, P) and i > 0) + (0 if _free(today, H, P) else 1)
    nxt = [p for p in P if today.isoformat() < p["start"] < h["start"] and dt.date.fromisoformat(p["start"]).weekday() < 5 and not any(x["start"] <= p["start"] <= x["end"] for x in H)]
    extra = f" Vorher ist noch frei: {', '.join(p['name'] + ' (' + _d(dt.date.fromisoformat(p['start'])) + ')' for p in nxt[:2])}." if nxt else ""
    return f"{h['name']}: {_d(start)} bis {_d(end)}. Noch {days} Tage, davon {school} Schultage.{extra}"

# ---------------- Noten ----------------
SUBJ = {"mathe": "Mathe", "mathematik": "Mathe", "deutsch": "Deutsch", "englisch": "Englisch", "english": "Englisch", "physik": "Physik", "chemie": "Chemie", "bio": "Bio", "biologie": "Bio",
        "geschichte": "Geschichte", "erdkunde": "Erdkunde", "geo": "Erdkunde", "gpg": "GPG", "ngp": "NGP", "ethik": "Ethik", "religion": "Religion", "reli": "Religion", "sport": "Sport",
        "musik": "Musik", "kunst": "Kunst", "informatik": "Informatik", "it": "IT", "wirtschaft": "Wirtschaft", "aws": "AWS", "wib": "WiB", "technik": "Technik", "französisch": "Französisch",
        "spanisch": "Spanisch", "latein": "Latein", "soziales": "Soziales", "ernährung": "Ernährung"}
BIG = r"schulaufgabe|klassenarbeit|klausur|große arbeit|ga\b"
def _grade(s: str) -> float | None:
    s = s.strip().lower().replace(",", "."); m = re.fullmatch(r"([1-6])\s*([+-]|plus|minus)?|([1-6]\.[0-9]{1,2})", s)
    if not m: return None
    if m.group(3): return float(m.group(3))
    v = float(m.group(1)); sg = m.group(2)
    return v - 0.25 if sg in ("+", "plus") else v + 0.25 if sg in ("-", "minus") else v

def grades_parse(t: str):
    G = r"([1-6](?:[.,]\d{1,2})?\s*(?:[+-]|plus|minus)?)"
    S = "|".join(sorted(SUBJ, key=len, reverse=True))
    m = re.search(rf"(?:hab|habe|ich hab|ich habe|bekommen|gekriegt|geschrieben)?.*?\b(?:in|im fach)\s+({S})\b.*?\b(?:eine?n?|ne|nen)\s+{G}(?=\s|$|\W)", t) \
        or re.search(rf"\b({S})\b[:\s]+(?:eine?\s+|ne\s+)?{G}\s*(?:in der|bei der|in|als)?\s*({BIG}|ex|stegreif|test|kurzarbeit|mündlich|abfrage|referat)?", t)
    sub_i, g_i = 1, 2
    if not m:
        m = re.search(rf"\b(?:eine?n?|ne|nen)\s+{G}\s+(?:in|im fach)\s+({S})\b", t); sub_i, g_i = 2, 1
    if m and re.search(r"\b(geschrieben|bekommen|gekriegt|zurück|note|hab|habe|schulaufgabe|ex|test|abfrage|mündlich|referat)\b", t):
        g = _grade(m.group(g_i))
        if g is not None and 1 <= g <= 6:
            big = bool(re.search(BIG, t)); kind = "Schulaufgabe" if big else ("mündlich" if re.search(r"mündlich|abfrage|referat|rechenschaft", t) else "Ex/Test")
            return ("add", SUBJ[m.group(sub_i)], g, kind)
    if re.search(r"(lösch\w*|vergiss|streich\w*)\s+(die\s+)?letzte\s+note", t): return ("undo",)
    m = re.search(rf"(?:wie steh|wie stehe|wie bin|was hab|was habe|schnitt|durchschnitt|noten)\w*\s.*?\b({S})\b", t) or re.search(rf"\b({S})-?(?:schnitt|noten)", t)
    if m and re.search(r"steh|schnitt|noten|note", t): return ("subject", SUBJ[m.group(1)])
    if re.search(r"(meine noten|notenschnitt|gesamtschnitt|wie steh ich (in der schule|insgesamt|überall)|notenübersicht|zeugnis.{0,20}(schätz|steh|prognose))", t): return ("all",)
    return None

def _avg(L):
    w = sum(2 if x["kind"] == "Schulaufgabe" else 1 for x in L)
    return round(sum(x["g"] * (2 if x["kind"] == "Schulaufgabe" else 1) for x in L) / w, 2) if w else None
def _n(x: float) -> str: return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")

def grades(cmd) -> str:
    L = state.get("grades", []) or []
    if cmd[0] == "add":
        _, sub, g, kind = cmd; L.append({"ts": time.time(), "sub": sub, "g": g, "kind": kind}); state.put("grades", L)
        a = _avg([x for x in L if x["sub"] == sub])
        msg = {1: "Sauber, stark!", 2: "Gut gemacht!"}.get(int(g + 0.49), "Notiert." if g < 4 else "Abhaken, nächstes Mal wird's besser.")
        return f"{msg} {sub}: {_n(g)} ({kind}). Ihr Schnitt in {sub} ist jetzt {_n(a)}."
    if cmd[0] == "undo":
        if not L: return "Da ist keine Note zum Löschen."
        x = L.pop(); state.put("grades", L); return f"Gelöscht: {x['sub']} {_n(x['g'])}."
    if not L: return "Ich habe noch keine Noten von Ihnen. Sagen Sie einfach „hab in Mathe eine 2 geschrieben“, Schulaufgaben zählen doppelt."
    if cmd[0] == "subject":
        S = [x for x in L if x["sub"] == cmd[1]]
        if not S: return f"In {cmd[1]} habe ich noch keine Noten von Ihnen."
        return f"{cmd[1]}: Schnitt {_n(_avg(S))} aus {len(S)} Noten (" + ", ".join(f"{_n(x['g'])}{' SA' if x['kind'] == 'Schulaufgabe' else ''}" for x in S) + ")."
    subs = sorted({x["sub"] for x in L}, key=lambda s: _avg([x for x in L if x["sub"] == s]))
    parts = [f"{s} {_n(_avg([x for x in L if x['sub'] == s]))}" for s in subs]
    allavg = round(sum(_avg([x for x in L if x["sub"] == s]) for s in subs) / len(subs), 2)
    return f"Deine Schnitte: {', '.join(parts)}. Insgesamt etwa {_n(allavg)}." + (f" Am meisten Luft nach oben haben Sie in {subs[-1]}." if len(subs) > 1 and _avg([x for x in L if x['sub'] == subs[-1]]) >= 3 else "")

# ---------------- Lernmodus ----------------
def learn_parse(t: str):
    if re.search(r"(lernmodus|lern-?modus|pomodoro|fokusmodus|fokus-?modus|konzentrationsmodus)\s*(aus|beenden|stopp|stop|ende)|(fertig|genug) gelernt|lernen (beenden|aus)", t): return ("stop",)
    m = re.search(r"(?:lernmodus|pomodoro|fokusmodus|ich lern\w*(?: jetzt)?|lass uns lernen|ich will lernen)\b(?:.*?(\d{1,3})\s*(?:min|minuten))?(?:.*?\b(mathe|deutsch|englisch|physik|chemie|bio|geschichte|erdkunde|gpg|ngp|informatik|latein|französisch|spanisch|wirtschaft|vokabeln?))?", t)
    if m and not re.search(r"\b(lernplan|abfragen|frag mich)\b", t): return ("start", int(m.group(1) or 25), (m.group(2) or "").capitalize())
    if re.search(r"wie (viel|lange) (hab|habe) ich (diese woche |heute )?gelernt|lernzeit", t): return ("stats",)
    return None

def learn_log(minutes: int, subj: str):
    L = state.get("study", []) or []; L.append({"ts": time.time(), "min": minutes, "sub": subj}); state.put("study", L[-1000:])

def _m(n: int) -> str: return f"{n} Minute" + ("" if n == 1 else "n")
def learn_stats() -> str:
    L = [x for x in (state.get("study", []) or []) if x["ts"] > time.time() - 7 * 86400]
    if not L: return "Diese Woche hab ich noch keine Lernzeit notiert. Sagen Sie „Lernmodus 25 Minuten Mathe“, dann zähl ich mit."
    tot = sum(x["min"] for x in L); by = {}
    for x in L: by[x["sub"] or "allgemein"] = by.get(x["sub"] or "allgemein", 0) + x["min"]
    today = sum(x["min"] for x in L if dt.datetime.fromtimestamp(x["ts"], TZ).date() == dt.date.today())
    return f"Diese Woche haben Sie {_m(tot)} gelernt ({', '.join(f'{k} {v}' for k, v in sorted(by.items(), key=lambda kv: -kv[1]))}), heute {_m(today)}."

async def learn_end(minutes: int, subj: str):
    """Ende einer Lerneinheit (vom Planer aufgerufen): Zeit notieren, Musik pausieren, Pause ansagen."""
    s = state.get("learn_active")
    if not s: return
    state.put("learn_active", None); learn_log(minutes, subj)
    from jarvis.core import scheduler
    try:
        from jarvis.core import app
        if app.CLIENTS.get("pc"): await app.pc_call("spotify", {"cmd": "pause"})
    except Exception: pass
    done = sum(x["min"] for x in (state.get("study", []) or []) if dt.datetime.fromtimestamp(x["ts"], TZ).date() == dt.date.today())
    await scheduler.ANNOUNCE(f"⏰ {minutes} Minuten {subj + ' ' if subj else ''}geschafft, Chef! Heute schon {done} Minuten gelernt. Mach 5 Minuten Pause, steh auf, trink was. Sagen Sie „Lernmodus“, wenn's weitergeht.")
