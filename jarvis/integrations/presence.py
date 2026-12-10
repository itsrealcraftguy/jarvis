"""Anwesenheit: Ist das Handy des Chefs im Heim-WLAN? (Ping + ARP, ohne FRITZ!Box-Login, ohne App auf dem Handy)
- jede Minute pruefen; "weg" erst nach ABSENT_MIN Minuten ohne Antwort (Handys schlafen im WLAN gern kurz)
- Heimkommen: faellige "wenn ich heimkomme"-Erinnerungen + kurze Begruessung (nicht nachts, nur nach >= 30 Min weg)
- Gehen: "wenn ich gehe"-Erinnerungen
Handy: PRESENCE_HOST (Hostname im FRITZ!Box-DNS oder IP) in /etc/jarvis/.env
"""
import asyncio, datetime as dt, logging, os, re, socket, subprocess, time, zoneinfo
from jarvis.core import state
log = logging.getLogger("jarvis.presence"); TZ = zoneinfo.ZoneInfo("Europe/Berlin")
ABSENT_MIN = 12

def _host() -> str: return os.environ.get("PRESENCE_HOST", "")
def _seen_now() -> bool:
    h = _host()
    if not h: return False
    try: ip = socket.gethostbyname(h)
    except Exception: ip = state.get("presence_ip", "")
    if not ip: return False
    state.put("presence_ip", ip)
    for _ in range(2):
        if subprocess.run(["ping", "-c1", "-W1", ip], capture_output=True).returncode == 0: return True
        out = subprocess.run(["ip", "neigh", "show", ip], capture_output=True, text=True).stdout
        if re.search(r"REACHABLE|DELAY|PROBE", out): return True
        time.sleep(0.5)
    return False

def status() -> dict:
    p = state.get("presence", {}) or {}
    return {"home": p.get("home"), "since": p.get("since", 0), "last_seen": p.get("last_seen", 0), "enabled": bool(_host())}

def is_home() -> bool | None:
    """True/False, oder None wenn Anwesenheit nicht eingerichtet/unbekannt."""
    s = status(); return s["home"] if s["enabled"] else None

def _ago(ts: float) -> str:
    m = int((time.time() - ts) / 60)
    if m < 60: return f"{m} Minuten"
    h = m // 60; return f"{h} Stunde" if h == 1 else f"{h} Stunden"

def describe() -> str:
    s = status()
    if not s["enabled"]: return "Die Anwesenheit ist noch nicht eingerichtet, Chef."
    if s["home"] is None: return "Das weiß ich gerade noch nicht, Chef, ich schaue in der nächsten Minute nach."
    known = (state.get("presence", {}) or {}).get("since_known", True); m = (time.time() - s["since"]) / 60
    dur = "" if not known else " gerade erst angekommen" if (s["home"] and m < 3) else f", seit {_ago(s['since'])}"
    if s["home"]: return f"Sie sind zu Hause, Chef{(',' + dur) if dur.startswith(' gerade') else dur}."
    return f"Sie sind unterwegs, Chef{dur}."

# ---- Ortsbezogene Erinnerungen
def _you(t: str) -> str:
    """mein Ladekabel -> dein Ladekabel, ich Mama anrufe -> Mama anrufen."""
    t = t.strip(" .!")
    m = re.match(r"(?:dass\s+)?ich\s+(.+?)\s+(\w+?)e$", t)
    if m: t = f"{m.group(1)} {m.group(2)}en"
    for a, b in ((r"\bmeine(\w*)\b", r"deine\1"), (r"\bmein\b", "dein"), (r"\bmich\b", "dich"), (r"\bmir\b", "dir")): t = re.sub(a, b, t, flags=re.I)
    return t
def add_place_reminder(when: str, text: str) -> str:
    text = _you(text)
    L = state.get("place_reminders", []) or []; L.append({"when": when, "text": text, "t": time.time()}); state.put("place_reminders", L)
    warn = "" if _host() else " Die Anwesenheit ist aber noch nicht eingerichtet."
    return f"Alles klar, Chef. Ich erinnere Sie, {'wenn Sie nach Hause kommen' if when == 'home' else 'wenn Sie losgehen'}: {text}.{warn}"
def add_region_reminder(ev: str, region: str, text: str) -> str:
    text = _you(text); region = region.strip(" .")
    L = state.get("place_reminders", []) or []; L.append({"when": f"{ev}:{region.lower()}", "text": text, "t": time.time()}); state.put("place_reminders", L)
    known = [r for r in (state.get("loc_regions", {}) or {}) if region.lower() in r.lower() or r.lower() in region.lower()]
    hint = "" if known else f" Leg dafür in OwnTracks einen Ort „{region.capitalize()}“ an, sonst merke ich es nicht."
    return f"Alles klar, Chef. {'Wenn du bei ' + region.capitalize() + ' bist' if ev == 'enter' else 'Wenn du ' + region.capitalize() + ' verlässt'}, erinnere ich Sie: {text}.{hint}"
def take_region(name: str, ev: str) -> list:
    """Erinnerungen fuer einen OwnTracks-Ort (enter/leave) herausnehmen; Name tolerant (Teilwort)."""
    n = name.lower(); L = list_place_reminders(); due, rest = [], []
    for x in L:
        w = x.get("when", "")
        if w.startswith(ev + ":") and (w[len(ev) + 1:] in n or n in w[len(ev) + 1:]): due.append(x)
        else: rest.append(x)
    if due: state.put("place_reminders", rest)
    return due
def list_place_reminders() -> list: return state.get("place_reminders", []) or []
def _take(when: str) -> list:
    L = list_place_reminders(); due = [x for x in L if x["when"] == when]
    state.put("place_reminders", [x for x in L if x["when"] != when]); return due

def _on_arrive(away_s: float):
    from jarvis.core import notify
    due = _take("home"); now = dt.datetime.now(TZ); night = now.hour >= 23 or now.hour < 6
    parts = []
    if due: parts.append("Sie wollten daran erinnert werden: " + "; ".join(x["text"] for x in due) + ".")
    if away_s >= 30 * 60 and not night and not state.get("away_until"):
        try:
            from jarvis.integrations import schedule
            tom = now.date() + dt.timedelta(days=1)
            ex = schedule.exams_text(days=2)
            if "keine Probe" not in ex: parts.append(ex)
            apps = schedule.appointments_text(now.date(), now.date())
            if apps and "keine" not in apps.lower() and "nichts" not in apps.lower(): parts.append(apps)
        except Exception as e: log.warning("arrive info: %s", str(e)[:80])
        msg = "🏠 Willkommen zurück, Chef." + ((" " + " ".join(parts)) if parts else "")
    elif due: msg = "🏠 " + " ".join(parts)
    else: return
    notify.text(msg)

def _on_leave():
    from jarvis.core import notify
    due = _take("leave")
    if due: notify.text("🚪 Sie sind los, Chef. Sie wollten daran denken: " + "; ".join(x["text"] for x in due) + ".")

async def poll():
    if not _host(): return
    seen = await asyncio.to_thread(_seen_now); p = state.get("presence", {}) or {}; now = time.time()
    if seen: p["last_seen"] = now
    home = p.get("home")
    if home is None:                                   # erster Lauf: nur Zustand setzen, nichts melden
        p.update(home=seen, since=now, since_known=False); state.put("presence", p); return
    if seen and not home:
        away = now - p.get("since", now); p.update(home=True, since=now, since_known=True); state.put("presence", p)
        log.info("Chef ist nach Hause gekommen (weg %.0f Min)", away / 60); _flow("Heimkommen")
        await asyncio.to_thread(_on_arrive, away)
    elif not seen and home and now - p.get("last_seen", now) > ABSENT_MIN * 60:
        p.update(home=False, since=p.get("last_seen", now), since_known=True); state.put("presence", p)
        log.info("Chef ist unterwegs"); _flow("Gegangen")
        await asyncio.to_thread(_on_leave)
    else: state.put("presence", p)

def _flow(label):
    try:
        from jarvis.core import flows; flows.emit("y:Handy", "r:zuhause", label, "in")
    except Exception: pass
