"""Weckanruf: 'ruf mich morgen um halb sieben an' / 'weck mich um 6:30 per Anruf' -> Jarvis ruft das Handy an,
sagt guten Morgen + kurzen Tagesueberblick und bleibt fuers Gespraech in der Leitung."""
import asyncio, datetime as dt, re, zoneinfo
TZ = zoneinfo.ZoneInfo("Europe/Berlin")
NUM = {"zwölf": 12, "elf": 11, "zehn": 10, "neun": 9, "acht": 8, "sieben": 7, "sechs": 6, "fünf": 5, "vier": 4, "drei": 3, "zwei": 2, "eins": 1, "ein": 1}
RX = re.compile(r"(?:ruf mich|weck mich|wecke mich)\b(.*)", re.I)
def parse(text: str):
    """-> datetime oder None. Nur wenn Anruf gemeint ist ('ruf mich ... an' oder 'weck mich ... per anruf/telefon')."""
    t = text.lower().strip(" .!?")
    m = RX.search(t)
    if not m: return None
    rest = m.group(1)
    for w, n in NUM.items(): rest = re.sub(rf"\b{w}\b", str(n), rest)
    if t.startswith(("weck", "wecke")) and not re.search(r"anruf|telefon|ruf", t): return None
    if not re.search(r"\ban\b|anruf|telefon", t): return None
    h = mi = None
    mm = re.search(r"halb\s+(\d{1,2})", rest)
    if mm: h, mi = int(mm.group(1)) - 1, 30
    mm = mm or re.search(r"viertel nach\s+(\d{1,2})", rest)
    if mm and h is None: h, mi = int(mm.group(1)), 15
    if h is None:
        mm = re.search(r"viertel vor\s+(\d{1,2})", rest)
        if mm: h, mi = int(mm.group(1)) - 1, 45
    if h is None:
        mm = re.search(r"(\d{1,2})(?:[:.](\d{2})|\s*uhr\s*(\d{1,2})?)", rest) or re.search(r"\bum\s+(\d{1,2})()()\b", rest)
        if not mm: return None
        h = int(mm.group(1)); mi = int(mm.group(2) or mm.group(3) or 0)
    if not (0 <= h <= 23 and 0 <= mi <= 59): return None
    now = dt.datetime.now(TZ); day = now.date()
    if "übermorgen" in rest: day += dt.timedelta(days=2)
    elif "morgen" in rest.replace("übermorgen", ""): day += dt.timedelta(days=1)
    when = dt.datetime.combine(day, dt.time(h, mi), TZ)
    if when <= now: when += dt.timedelta(days=1)
    return when

async def run():
    from jarvis.integrations import briefing
    from jarvis.core import notify
    now = dt.datetime.now(TZ)
    try: info = await asyncio.wait_for(asyncio.to_thread(briefing.build), 20)
    except Exception: info = ""
    msg = f"Guten Morgen. Es ist {now.hour} Uhr {now.minute if now.minute else ''}. ".replace("  ", " ") + (info[:400] if info else "")
    await asyncio.to_thread(notify.call, msg, True)

def schedule(when: dt.datetime) -> str:
    from jarvis.core import scheduler
    scheduler.sched.add_job(run, "date", run_date=when, id=f"wakecall-{when:%Y%m%d%H%M}", replace_existing=True)
    tag = "heute" if when.date() == dt.date.today() else "morgen" if when.date() == dt.date.today() + dt.timedelta(days=1) else when.strftime("am %d.%m.")
    return f"Alles klar, Chef. Ich rufe Sie {tag} um {when.hour} Uhr{(' ' + str(when.minute)) if when.minute else ''} an und sage Ihnen, was ansteht."
