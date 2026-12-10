"""Proaktives Jarvis: Rueckfragen mit 'Ja', Nachtschicht (Aufgaben ueber Nacht), Wochenrueckblick, Hinweis beim Anruf."""
import asyncio, re, time, datetime as dt, zoneinfo, logging
from jarvis.core import state, notify, confirm
log = logging.getLogger("jarvis.proactive"); TZ = zoneinfo.ZoneInfo("Europe/Berlin")
NOREPLY = re.compile(r"no-?reply|noreply|newsletter|do-?not-?reply|mailer-daemon|notification", re.I)

# ---------- Zaehler fuer den Wochenrueckblick ----------
def stats() -> dict:
    counters = state.get("stats", {})
    previous = counters.pop("claude", 0)  # Statistiken von Installationen vor dem Backend-Wechsel.
    if previous:
        counters["ai"] = counters.get("ai", 0) + previous
    return counters

def count(kind: str):
    counters = stats()
    counters[kind] = counters.get(kind, 0) + 1
    state.put("stats", counters)

# ---------- Rueckfragen ----------
def _unanswered_mails():
    from jarvis.integrations import google
    g = google.gm(); out = []
    ths = g.users().threads().list(userId="me", q="in:sent older_than:3d newer_than:14d", maxResults=15).execute().get("threads", [])
    for t in ths:
        d = g.users().threads().get(userId="me", id=t["id"], format="metadata", metadataHeaders=["To", "Subject", "Message-ID"]).execute()
        last = d["messages"][-1]
        if "SENT" not in last.get("labelIds", []): continue
        h = {x["name"].lower(): x["value"] for x in last["payload"]["headers"]}
        to = h.get("to", "")
        if not to or NOREPLY.search(to): continue
        days = int((time.time() * 1000 - int(last["internalDate"])) / 86400000)
        if days >= 3: out.append({"thread": t["id"], "to": to.split(",")[0], "subject": h.get("subject", ""), "msgid": h.get("message-id", ""), "days": days})
    return out

def candidates():
    """[(schluessel, frage, aktion)]"""
    from jarvis.integrations import google, schedule
    c = []
    try:
        for m in _unanswered_mails()[:3]:
            who = re.sub(r"<.*?>", "", m["to"]).strip(' "') or m["to"]
            def fn(m=m):
                body = "Hallo,\n\nich wollte kurz nachfragen, ob meine Nachricht angekommen ist und ob es dazu schon etwas Neues gibt.\n\nViele Grüße"
                google.reply_draft({"from": m["to"], "subject": m["subject"], "msgid": m["msgid"], "thread": m["thread"]}, body)
                return "Der Entwurf liegt in Gmail, Chef. Gesendet habe ich nichts."
            c.append(("mail:" + m["thread"], f"Auf deine Mail an {who} mit dem Betreff {m['subject']} kam seit {m['days']} Tagen keine Antwort. Soll ich einen Nachfass-Entwurf schreiben?", fn))
    except Exception as e: log.warning("mails: %s", str(e)[:100])
    try:
        from jarvis.integrations import whatsapp
        for d, name in whatsapp.birthdays(1):
            if whatsapp.already_greeted(name, d): continue
            def fnb(d=d, name=name):
                from jarvis.core import confirm
                q = whatsapp.propose_birthday(d, name); f = confirm._pending.get("fn")
                confirm._pending["fn"] = None
                return f() if f else q
            when = "heute" if d == dt.date.today() else "morgen"
            c.append((f"bday:{d}:{name}", f"{name} hat {when} Geburtstag, Chef. Soll ich {name} {'gleich' if when == 'heute' else 'morgen um neun'} in deinem Namen auf WhatsApp gratulieren? („{whatsapp.birthday_text(name)}“)", fnb))
    except Exception as e: log.warning("bday: %s", str(e)[:100])
    try:
        today = dt.date.today(); end = today + dt.timedelta(days=3)
        ex = [(d, n) for d, n, typ in schedule._edu_events(5) if (schedule.EXAM.search(n) or typ in ("test", "exam", "ctest")) and today <= d <= end]
        gc = schedule._gcal_events(today, end) if ex else []
        for d, n in ex:
            if any(gd == d and (n.lower()[:8] in gn.lower() or schedule.EXAM.search(gn)) for gd, gn, _ in gc): continue
            def fn2(d=d, n=n): return google.create_event(n, dt.datetime.combine(d, dt.time(8, 0), TZ))
            c.append((f"exam:{d}:{n}"[:80], f"Am {schedule.spoken_date(d)} steht {n} an, das steht aber nicht in deinem Kalender. Soll ich es eintragen?", fn2))
    except Exception as e: log.warning("exams: %s", str(e)[:100])
    return c

async def run():
    """Alle 2 h (09-21 Uhr): hoechstens eine neue Rueckfrage; Antwort 'Ja'/'Nein' per Sprache, Telefon oder Telegram."""
    h = dt.datetime.now(TZ).hour
    if h < 9 or h >= 21 or confirm.pending_text() or state.muted(): return
    asked = {k: v for k, v in state.get("pq_asked", {}).items() if time.time() - v < 3 * 86400}
    try: cands = await asyncio.to_thread(candidates)
    except Exception as e: log.error("candidates: %s", e); return
    for key, text, fn in cands:
        if key in asked: continue
        asked[key] = time.time(); state.put("pq_asked", asked)
        confirm.request(text, fn, ttl=6 * 3600)
        await asyncio.to_thread(notify.text, "❓ " + text + " Antworte mit „Ja“ oder „Nein“.")
        return

def phone_hint() -> str:
    """Was Jarvis beim Anruf von sich aus anspricht."""
    q = confirm.pending_text()
    if q: return "Übrigens: " + q
    try:
        from jarvis.integrations import schedule
        t = dt.date.today() + dt.timedelta(days=1)
        ex = [n for d, n, typ in schedule._edu_events(3) if d == t and (schedule.EXAM.search(n) or typ in ("test", "exam", "ctest"))]
        if ex: return f"Übrigens: Morgen steht {ex[0]} an."
    except Exception: pass
    return ""

# ---------- Nachtschicht ----------
def add_night(task: str) -> str:
    q = state.get("night_q", []); q.append({"t": task.strip(), "ts": time.time()}); state.put("night_q", q)
    return f"Gemerkt, Chef. Ich arbeite das heute Nacht ab und melde mich morgen früh. Aktuell {len(q)} Aufgabe{'n' if len(q) != 1 else ''} in der Nachtschicht."
def list_night() -> str:
    q = state.get("night_q", [])
    return "Die Nachtschicht ist leer, Chef." if not q else "In der Nachtschicht: " + "; ".join(x["t"] for x in q) + "."
def clear_night() -> str: state.put("night_q", []); return "Nachtschicht geleert, Chef."

async def night_run():
    from jarvis.brain import codex_bridge
    q = state.get("night_q", [])
    if not q: return
    res, rest = [], []
    for it in q[:6]:
        try:
            out, _ = await codex_bridge.ask("[Nachtaufgabe. Recherchiere bei Bedarf im Web. Antworte mit dem Ergebnis auf Deutsch in höchstens 8 Sätzen, ohne Markdown.] " + it["t"], context="")
            res.append({"t": it["t"], "r": out})
        except RuntimeError: rest.append(it)             # Limit -> bleibt in der Warteschlange
        except Exception as e: log.error("night %s", e); rest.append(it)
    state.put("night_q", rest + q[6:]); state.put("night_res", state.get("night_res", []) + res)
    if res: await asyncio.to_thread(notify.text, "🌙 Nachtschicht erledigt:\n\n" + "\n\n".join(f"• {r['t']}\n{r['r']}" for r in res))

def night_summary() -> str:
    res = state.get("night_res", [])
    if not res: return ""
    state.put("night_res", [])
    kurz = "; ".join(f"{r['t']}: {re.split(r'(?<=[.!?]) ', r['r'].strip())[0]}" for r in res[:3])
    return f"Über Nacht habe ich {len(res)} Aufgabe{'n' if len(res) != 1 else ''} erledigt. {kurz} Alles Weitere steht in Telegram."

# ---------- Wochenrueckblick ----------
async def weekly_text() -> str:
    from jarvis.integrations import schedule, google
    today = dt.date.today(); a = today + dt.timedelta(days=1) if today.weekday() == 6 else today + dt.timedelta(days=7 - today.weekday()); b = a + dt.timedelta(days=6)
    p = ["Wochenrückblick, Chef."]
    s = stats(); n = s.get("cmd", 0)
    if n: p.append(f"Diese Woche habe ich {n} Befehle erledigt, davon {n - s.get('ai', 0)} direkt und {s.get('ai', 0)} mit Nachdenken.")
    for label, f in (("Termine", lambda: schedule.appointments_text(a, b)), ("Proben", lambda: ""), ("Hausaufgaben", schedule.homework_text)):
        try:
            t = await asyncio.to_thread(f)
            if t: p.append(t)
        except Exception: pass
    try:
        ex = [(d, nm) for d, nm, typ in await asyncio.to_thread(schedule._edu_events, 10) if a <= d <= b and (schedule.EXAM.search(nm) or typ in ("test", "exam", "ctest"))]
        if ex: p.append("Proben und Tests nächste Woche: " + "; ".join(f"{schedule.spoken_date(d)} {nm}" for d, nm in ex) + ".")
    except Exception: pass
    try:
        un = await asyncio.to_thread(_unanswered_mails)
        if un: p.append(f"{len(un)} deiner Mails warten seit Tagen auf Antwort.")
    except Exception: pass
    try:                                    # Gesundheit, Geld, offene Follow-ups (nur wenn etwas notiert ist)
        from jarvis.integrations import life
        if life._week(state.get("health", []) or []): p.append(life.health(("sum",)))
        if [x for x in (state.get("money", []) or []) if x["ts"] > time.time() - 7 * 86400]:
            wk = [x for x in state.get("money", []) if x["ts"] > time.time() - 7 * 86400 and x["amt"] < 0]
            if wk: p.append(f"Diese Woche hast du {life._eur(-sum(x['amt'] for x in wk))} ausgegeben.")
        fu = state.get("followups", []) or []
        if fu: p.append("Du wartest noch auf Antwort von " + ", ".join(x["who"] for x in fu) + ".")
    except Exception as e: log.warning("weekly life: %s", str(e)[:80])
    try:                                    # Lernzeit + naechste Ferien
        from jarvis.integrations import student
        if [x for x in (state.get("study", []) or []) if x["ts"] > time.time() - 7 * 86400]: p.append(student.learn_stats())
        p.append(student.holidays_text("").split(". Vorher")[0] + ".")
    except Exception as e: log.warning("weekly student: %s", str(e)[:80])
    try:                                    # PC: heissester Moment der Woche
        h = [x for x in (state.get("pc_hist", []) or []) if x.get("gpu") and x["ts"] > time.time() - 7 * 86400]
        if h: p.append(f"Deine Grafikkarte war diese Woche höchstens {max(x['gpu'] for x in h)} Grad warm.")
    except Exception: pass
    state.put("stats", {})
    return " ".join(p)

async def weekly(announce):
    await announce(await weekly_text())
