"""Recent EduPage changes for the owner, including timetable diffs."""
import datetime as dt
import re
from zoneinfo import ZoneInfo

from jarvis.core import state
from jarvis.integrations import edupage

TZ = ZoneInfo("Europe/Berlin")
KEY = "school_changes"


def matches(text):
    return bool(re.fullmatch(
        r"(?:zeig(?:e)? (?:mir )?(?:die )?)?schul(?:überblick|übersicht)|"
        r"was (?:hat sich|ist) (?:seit gestern )?(?:in |bei |auf )?(?:der schule|edupage) "
        r"(?:seit gestern )?(?:geändert|neu)|was hat sich seit gestern geändert|"
        r"was (?:ist|gibt es) neu(?:es)? (?:in der schule|bei edupage|auf edupage)", text))


def record(items):
    if not items:
        return
    now = dt.datetime.now(TZ).timestamp()

    def update(rows):
        by_key = {row["key"]: row for row in rows if now - row["time"] < 7 * 86400}
        for item in items:
            by_key.setdefault(item["key"], {"key": item["key"], "text": item["text"], "time": now})
        return list(by_key.values())[-150:]

    state.update(KEY, update, default=[])


def report():
    now = dt.datetime.now(TZ)
    start = dt.datetime.combine(now.date() - dt.timedelta(days=1), dt.time(), TZ)
    rows = {row["key"]: row for row in state.get(KEY, []) if row["time"] >= start.timestamp()}
    try:
        for event in edupage.notifications():
            stamp = getattr(event, "created_at", None) or event.timestamp
            if stamp is None or getattr(event, "is_removed", False):
                continue
            stamp = stamp.replace(tzinfo=TZ) if stamp.tzinfo is None else stamp.astimezone(TZ)
            if not start <= stamp <= now:
                continue
            kind = str(event.event_type).rsplit(".", 1)[-1]
            if kind not in ("HOMEWORK", "EVENT", "SUBSTITUTION"):
                continue
            label = (event.text or "").strip() if kind != "SUBSTITUTION" else ""
            if kind == "SUBSTITUTION":
                label = "Neue Vertretung in EduPage"
            if label:
                tag = {"HOMEWORK": "Hausaufgabe", "EVENT": "Schuleintrag", "SUBSTITUTION": "Vertretung"}[kind]
                key = f"ev:{event.event_id}"
                rows.setdefault(key, {"text": f"{tag}: {label}", "time": stamp.timestamp()})
        missing = False
    except Exception:
        missing = True
    if not rows:
        return ("EduPage konnte ich gerade nicht prüfen." if missing else
                "Seit gestern habe ich keine neuen Hausaufgaben, Termine oder Planänderungen gefunden.")
    recent = sorted(rows.values(), key=lambda row: row["time"], reverse=True)[:10]
    return "Schuländerungen seit gestern:\n" + "\n".join(f"• {row['text']}" for row in recent) + (
        "\nEduPage konnte ich gerade nur aus meinem Verlauf prüfen." if missing else "")
