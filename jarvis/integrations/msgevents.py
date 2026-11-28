"""Termine aus eingehenden WhatsApp-Nachrichten erkennen und dem Boss zum Eintragen vorschlagen (nur nach seinem Ja)."""
import datetime as dt, json, logging, re, time, zoneinfo
from jarvis.core import state
log = logging.getLogger("jarvis.msgevents"); TZ = zoneinfo.ZoneInfo("Europe/Berlin")
WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
TIMEISH = re.compile(r"\b(heute|morgen|übermorgen|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|wochenende|nächste woche|\d{1,2}(:\d{2})?\s*uhr|um \d{1,2}(:\d{2})?|\d{1,2}\.\d{1,2}\.?|halb \w+|viertel (vor|nach) \w+)\b", re.I)
PLANISH = re.compile(r"\b(treffen|zocken|kommst|komm|kommen|party|feier|geburtstag|training|termin|essen|kino|schwimmen|fußball|fussball|spiel|abholen|vorbei|ausflug|lernen|zusammen|bock|lust|zeit|date|treff|um)\b", re.I)

def candidate(text: str) -> bool:
    return bool(text) and len(text) < 600 and bool(TIMEISH.search(text)) and bool(PLANISH.search(text))

def extract(sender: str, group: str | None, text: str) -> dict | None:
    import asyncio
    from jarvis.brain import claude_bridge
    now = dt.datetime.now(TZ)
    prompt = (f"Heute ist {['Montag','Dienstag','Mittwoch','Donnerstag','Freitag','Samstag','Sonntag'][now.weekday()]}, {now:%d.%m.%Y}, {now:%H:%M} Uhr. "
              f"Eine WhatsApp-Nachricht an den Boss von {sender}" + (f" in der Gruppe „{group}“" if group else "") + f": „{text}“\n"
              "Ist das ein konkreter Termin-Vorschlag oder eine Verabredung, die der Boss in den Kalender eintragen könnte (mit erkennbarem Tag)? "
              "Antworte NUR mit JSON: {\"termin\": true/false, \"titel\": \"kurz, z. B. Zocken mit Max\", \"datum\": \"YYYY-MM-DD\", \"uhrzeit\": \"HH:MM oder null\", \"sicher\": 0-100}. "
              "Allgemeines Gerede, Vergangenes oder vage Ideen ohne Tag: termin false.")
    try:
        out, _ = asyncio.run(claude_bridge.ask(prompt, context="", effort="low"))
        j = json.loads(re.search(r"\{.*\}", out, re.S).group(0))
    except Exception as e: log.warning("extract: %s", str(e)[:80]); return None
    if not j.get("termin") or int(j.get("sicher", 0)) < 55: return None
    try: d = dt.date.fromisoformat(j["datum"])
    except Exception: return None
    if d < now.date() or d > now.date() + dt.timedelta(days=120): return None
    t = None
    if j.get("uhrzeit"):
        try: t = dt.time.fromisoformat(j["uhrzeit"])
        except Exception: t = None
    return {"title": (j.get("titel") or "Termin")[:60], "date": d, "time": t}

def already_in_calendar(ev: dict) -> bool:
    try:
        from jarvis.integrations import schedule
        words = [w for w in re.findall(r"\w{4,}", ev["title"].lower())]
        for d, name, t in schedule._gcal_events(ev["date"], ev["date"], skip_holidays=True):
            if any(w in name.lower() for w in words): return True
    except Exception: pass
    return False

def handle(msg: dict):
    """Aus dem WhatsApp-Posteingang (Konto des Boss) aufgerufen."""
    text = (msg.get("text") or "").strip(); chat = msg.get("chat", "")
    if not candidate(text): return
    asked = state.get("msgev_asked", {}) or {}
    if time.time() - asked.get(chat, 0) < 6 * 3600: return
    ev = extract(msg.get("name") or "jemand", msg.get("group"), text)
    if not ev or already_in_calendar(ev): return
    asked[chat] = time.time(); state.put("msgev_asked", dict(list(asked.items())[-200:]))
    from jarvis.core import confirm, notify
    from jarvis.integrations import google
    when = f"{WD[ev['date'].weekday()]}, {ev['date']:%d.%m.}" + (f" um {ev['time']:%H:%M}" if ev["time"] else " (ganztägig)")
    def do():
        if ev["time"]: return google.create_event(ev["title"], dt.datetime.combine(ev["date"], ev["time"], TZ))
        return google.create_allday(ev["title"], ev["date"])
    q = confirm.request(f"📅 {msg.get('name') or 'Jemand'}" + (f" ({msg['group']})" if msg.get("group") else "") + f" schreibt: „{text[:140]}“\nSoll ich „{ev['title']}“ am {when} eintragen?", do, ttl=6 * 3600)
    notify.text(q.replace(" Soll ich das tun, Boss?", ""))
