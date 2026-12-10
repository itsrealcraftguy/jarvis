"""Schul-Helfer: 19:00 vor Schultagen an faellige Hausaufgaben erinnern; 17:00 bei Proben in <= 3 Tagen einmalig Lernplan/Abfragen anbieten."""
import asyncio, datetime as dt, logging, time, zoneinfo
from jarvis.core import state
log = logging.getLogger("jarvis.schoolhelp"); TZ = zoneinfo.ZoneInfo("Europe/Berlin")
WD = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]

def _away() -> bool:
    try: return time.time() < float(state.get("away_until", 0) or 0)
    except Exception: return False

def homework_items() -> list[tuple[dt.date, str]]:
    from jarvis.integrations import edupage
    today = dt.date.today()
    out = []
    for ev in edupage.notifications():
        if (not str(ev.event_type).endswith(".HOMEWORK") or getattr(ev, "is_done", False)
                or getattr(ev, "is_removed", False)):
            continue
        due = edupage.homework_due(ev)
        if due is not None and due >= today:
            out.append((due, (ev.text or "").strip()))
    return sorted(set(out))

def exam_items(days: int = 3) -> list[tuple[dt.date, str]]:
    from jarvis.integrations import schedule
    today = dt.date.today(); items = [(d, n) for d, n, typ in schedule._edu_events(days + 1) if schedule.EXAM.search(n) or typ in ("test", "exam", "ctest")]
    try: items += [(d, n) for d, n, t in schedule._gcal_events(today, today + dt.timedelta(days=days)) if schedule.EXAM.search(n)]
    except Exception: pass
    return sorted({(d, n) for d, n in items if today <= d <= today + dt.timedelta(days=days)})

def next_school_day(d: dt.date) -> dt.date:
    n = d + dt.timedelta(days=1)
    while n.weekday() >= 5: n += dt.timedelta(days=1)
    return n

def homework_reminder_text() -> str | None:
    today = dt.date.today(); tom = today + dt.timedelta(days=1)
    if tom.weekday() >= 5: return None                       # Fr/Sa abend: morgen keine Schule
    due = [t for d, t in homework_items() if d == tom]
    if not due: return None
    return "📚 Für morgen haben Sie noch Hausaufgaben, Chef:\n" + "\n".join(f"• {t}" for t in due[:6]) + "\n\nSchon erledigt? Wenn Sie Hilfe brauchen, schreiben Sie mir einfach."

def exam_nudge_text() -> str | None:
    done = state.get("exam_nudged", {}) or {}; new = []
    for d, n in exam_items(3):
        k = f"{d}:{n}"
        if k not in done: new.append((d, n)); done[k] = time.time()
    if not new: return None
    state.put("exam_nudged", dict(list(done.items())[-60:]))
    def when(d):
        k = (d - dt.date.today()).days
        return "morgen" if k == 1 else "heute" if k == 0 else f"am {WD[d.weekday()]}"
    lines = [f"• {n} – {when(d)}" for d, n in new]
    return "📝 Probe-Alarm, Chef:\n" + "\n".join(lines) + "\n\nSoll ich Ihnen einen kleinen Lernplan machen und Sie abfragen? Schreiben Sie mir einfach, welche Themen drankommen, z. B. „frag mich ab zu Bruchrechnung“."

async def evening():
    if _away(): return
    try: msg = await asyncio.to_thread(homework_reminder_text)
    except Exception as e: log.warning("hausaufgaben: %s", str(e)[:100]); return
    if msg:
        from jarvis.core import notify; await asyncio.to_thread(notify.text, msg)

async def exams():
    if _away(): return
    try: msg = await asyncio.to_thread(exam_nudge_text)
    except Exception as e: log.warning("proben: %s", str(e)[:100]); return
    if msg:
        from jarvis.core import notify; await asyncio.to_thread(notify.text, msg)
