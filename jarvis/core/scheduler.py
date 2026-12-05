"""Timer, Wecker, Erinnerungen (APScheduler, SQLite -> ueberlebt Neustarts)."""
import asyncio, re, datetime as dt, zoneinfo, logging
import dateparser
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from jarvis.core.config import DATA
TZ = zoneinfo.ZoneInfo("Europe/Berlin"); log = logging.getLogger("jarvis.scheduler")
sched: AsyncIOScheduler | None = None
ANNOUNCE = None   # wird von app.py gesetzt: async fn(text)

def start(announce):
    global sched, ANNOUNCE
    ANNOUNCE = announce
    sched = AsyncIOScheduler(timezone=TZ, jobstores={"default": SQLAlchemyJobStore(url=f"sqlite:///{DATA}/jobs.sqlite")})
    sched.start()

async def fire(text: str, kind: str):
    msg = {"timer": f"Der Timer ist abgelaufen, Boss.", "wecker": "Guten Morgen Boss. Der Wecker klingelt.", "erinnerung": f"Erinnerung, Boss: {text}"}[kind]
    log.info("feuer %s %r", kind, text)
    try:
        from jarvis.core import flows; flows.emit("r:kalender", "r:ich", msg, "in")
    except Exception: pass
    await ANNOUNCE(msg, urgent=True)

NUM = {"ein":1,"eine":1,"einer":1,"zwei":2,"drei":3,"vier":4,"fünf":5,"sechs":6,"sieben":7,"acht":8,"neun":9,"zehn":10,"fünfzehn":15,"zwanzig":20,"dreißig":30,"vierzig":40,"fünfundvierzig":45,"sechzig":60}
def _n(s): return int(s) if s.isdigit() else NUM.get(s, 0)

def parse(text: str):
    """Gibt Antworttext zurueck oder None."""
    t = text.lower().strip(" .!?")
    m = re.search(r"timer (?:für |auf )?(\w+)\s*(sekunden?|minuten?|stunden?)", t) or re.search(r"(\w+)\s*(sekunden?|minuten?|stunden?)[- ]timer", t)
    if m and _n(m.group(1)):
        n = _n(m.group(1)); u = m.group(2)[:3]; secs = n * {"sek": 1, "min": 60, "stu": 3600}[u]
        sched.add_job(fire, "date", run_date=dt.datetime.now(TZ) + dt.timedelta(seconds=secs), args=["", "timer"])
        return f"Timer läuft, Boss: {n} {m.group(2).capitalize()}."
    m = re.search(r"\b(wecker|weck mich|erinner\w* mich)\b", t)
    if m:
        kind = "wecker" if m.group(1) in ("wecker", "weck mich") or "wecker" in t else "erinnerung"
        tt = re.sub(r"(\d{1,2}) uhr (\d{1,2})", r"\1:\2", t); tt = re.sub(r"(\d{1,2}) uhr", r"\1:00", tt)
        mt = re.search(r"((?:heute|morgen|übermorgen|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)\s+)?(?:um\s+)?(\d{1,2}:\d{2})", tt)
        if not mt: return "Wann genau, Boss?"
        when = dateparser.parse((mt.group(1) or "") + mt.group(2), languages=["de"], settings={"PREFER_DATES_FROM": "future", "TIMEZONE": "Europe/Berlin", "RETURN_AS_TIMEZONE_AWARE": True})
        if not when: return "Wann genau, Boss?"
        if when <= dt.datetime.now(TZ): when += dt.timedelta(days=1)
        what = tt.split(" an ", 1)[1] if " an " in tt and kind == "erinnerung" else ""
        sched.add_job(fire, "date", run_date=when, args=[what, kind])
        tag = ["Montag","Dienstag","Mittwoch","Donnerstag","Freitag","Samstag","Sonntag"][when.weekday()]
        return f"Notiert, Boss. {tag} um {when.strftime('%H:%M')}."
    return None

def list_jobs() -> str:
    jobs = [j for j in sched.get_jobs() if j.func is fire]
    if not jobs: return "Es läuft nichts, Boss."
    out = []
    for j in sorted(jobs, key=lambda x: x.next_run_time):
        kind = j.args[1]; w = j.next_run_time.astimezone(TZ); mins = int((w - dt.datetime.now(TZ)).total_seconds() // 60)
        out.append(("Timer" if kind == "timer" else "Wecker" if kind == "wecker" else "Erinnerung") + (f" {j.args[0]}" if j.args[0] else "") + (f" in {mins} Minuten" if mins < 120 else f" um {w.strftime('%H:%M')}"))
    return ". ".join(out) + "."
def cancel_all(kind: str | None = None, about: str | None = None) -> int:
    """Alle (oder nur passende: 'hsv' trifft 'hsv gegen bayern') Timer/Wecker/Erinnerungen loeschen."""
    n = 0; words = [w for w in re.findall(r"\w+", (about or "").lower()) if len(w) > 2 and w not in ("das", "den", "die", "der", "spiel")]
    for j in list(sched.get_jobs()):
        if j.func is not fire or (kind is not None and j.args[1] != kind): continue
        if words and not any(w in (j.args[0] or "").lower() for w in words): continue
        j.remove(); n += 1
    return n
