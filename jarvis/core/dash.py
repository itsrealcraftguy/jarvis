"""Kontrollzentrum: sammelt alles fuer /control (Systeme, Heute, Aufgaben, Listen, Orte, Gedaechtnis, Protokoll) und fuehrt Klick-Aktionen aus.
Zugriff nur mit DASH_KEY (Heimnetz/VPN)."""
import asyncio, datetime as dt, json, os, re, time, httpx
from jarvis.core import state
from jarvis.core.config import DATA

def _tok(): return {"Authorization": "Bearer " + os.environ.get("INTERNAL_TOKEN", "")}
async def _get(url, **kw):
    try:
        async with httpx.AsyncClient(timeout=4) as c: return (await c.get(url, **kw)).json()
    except Exception: return None

def _safe(fn, default=None):
    try: return fn()
    except Exception: return default

async def collect(clients: list) -> dict:
    from jarvis.core import actions, tasks
    from jarvis.integrations import lists, watch, presence, location, energy, schedule, briefing
    from jarvis.brain import codex_bridge
    ph, wa1, wa2 = await asyncio.gather(_get("http://127.0.0.1:8081/status"), _get("http://127.0.0.1:8082/status", headers=_tok()), _get("http://127.0.0.1:8083/status", headers=_tok()))
    wd = _safe(lambda: json.loads((DATA / "wd.json").read_text()), {}) or {}
    bad = {k: v.get("err") for k, v in (wd.get("bad") or {}).items() if v.get("n", 0) >= 2}
    chatgpt_configured = codex_bridge.configured()
    chatgpt_limited = time.time() < codex_bridge.limited_until()
    systems = [
        {"name": "Kern", "ok": True, "info": "läuft"},
        {"name": "Telefon", "ok": bool(ph and ph.get("reg") == "OK"), "info": (ph or {}).get("reg", "?")},
        {"name": "WhatsApp (du)", "ok": bool(wa1 and wa1.get("connected")), "info": "verbunden" if wa1 and wa1.get("connected") else "getrennt"},
        {"name": "WhatsApp (Jarvis)", "ok": bool(wa2 and wa2.get("connected")), "info": "verbunden" if wa2 and wa2.get("connected") else "getrennt"},
        {"name": "PC", "ok": "pc" in clients, "info": "verbunden" if "pc" in clients else "aus"},
        {"name": "Echo Show", "ok": "echo" in clients, "info": "verbunden" if "echo" in clients else "aus"},
        {"name": "ChatGPT", "ok": chatgpt_configured and not chatgpt_limited,
         "info": "Anmeldung fehlt" if not chatgpt_configured else "Limit → Notbetrieb" if chatgpt_limited else "bereit"},
    ]
    for k, v in bad.items(): systems.append({"name": k, "ok": False, "info": v})
    try:
        from jarvis.voice import eleven
        el = {"used": eleven.used(), "limit": 10000, "voice": "Jarvis Konrad" if eleven.voice() else "alt"}
    except Exception: el = None
    today = dt.date.today()
    evs = await asyncio.to_thread(lambda: _safe(lambda: [{"d": d.isoformat(), "t": t.strftime("%H:%M") if t else "", "n": n} for d, n, t in schedule._gcal_events(today, today + dt.timedelta(days=6))], []))
    weather = await asyncio.to_thread(lambda: _safe(lambda: briefing.weather_day(0), ""))
    from jarvis.integrations import schoolhelp
    hw = await asyncio.to_thread(lambda: _safe(lambda: [{"d": d.isoformat(), "n": n} for d, n in schoolhelp.homework_items()], []))
    ex = await asyncio.to_thread(lambda: _safe(lambda: [{"d": d.isoformat(), "n": n} for d, n in schoolhelp.exam_items(14)], []))
    pw = await asyncio.to_thread(lambda: _safe(lambda: round(energy.now_w())))
    climate = await asyncio.to_thread(lambda: _safe(_climate, []))
    from jarvis.core import scheduler
    rem = []
    if scheduler.sched:
        for j in scheduler.sched.get_jobs():
            if j.func is scheduler.fire: rem.append({"id": j.id, "kind": j.args[1], "what": j.args[0], "when": j.next_run_time.strftime("%d.%m. %H:%M")})
    places = [{"name": n, "addr": r.get("addr", "")} for n, r in location.regions().items()]
    ps = presence.status(); last = state.get("loc_last")
    return {
        "ts": time.time(), "halt": actions.halted(), "systems": systems, "eleven": el,
        "presence": {"home": ps.get("home"), "since": ps.get("since"), "where": _safe(lambda: location.describe(), ""), "loc_age": int(time.time() - last[2]) if last else None},
        "today": {"events": evs, "weather": weather, "homework": hw, "exams": ex},
        "energy_w": pw, "climate": climate, "pc": state.get("pc_last"),
        "tasks": [{k: x.get(k) for k in ("id", "t", "mode", "status", "created", "finished")} for x in tasks._all()[-12:]],
        "watches": [{"id": w["id"], "label": w["label"], "cond": w.get("cond", "")} for w in watch.all_()],
        "lists": {n: [x["t"] for x in L] for n, L in (state.get("lists", {}) or {}).items() if L},
        "list_titles": {n: lists.title(n) for n in (state.get("lists", {}) or {})},
        "reminders": rem, "place_reminders": presence.list_place_reminders(), "places": places,
        "actions": [{"ts": x["ts"], "k": x["k"], "d": x["d"]} for x in actions.entries(1)][-40:],
        "memory": _memory(),
    }

def _climate():
    from jarvis.integrations import climate
    out = []
    for r in climate.rooms():
        v = climate.read(r)
        if v: out.append({"room": climate.where(r).replace("In deinem Zimmer", "Dein Zimmer").replace("In der ", "").replace("Im ", "").replace("Bei ", ""), "t": v[0], "h": v[1]})
    return out

def _memory():
    from jarvis.brain import knowledge
    out = []
    for f in sorted(knowledge.ROOT.rglob("*.md")):
        body = [l.strip("-* ").strip() for l in f.read_text().splitlines() if l.strip() and not l.startswith("#")]
        out.append({"path": str(f.relative_to(knowledge.ROOT)), "area": f.parent.name, "title": f.stem.replace("-", " "), "text": " ".join(body)[:400]})
    return out

def act(a: dict) -> dict:
    from jarvis.core import actions, tasks
    from jarvis.integrations import lists, watch, location
    k = a.get("action")
    if k == "halt": return {"msg": actions.halt(bool(a.get("on")))}
    if k == "list_done": return {"msg": lists.remove([a["item"]], a.get("list", "einkauf"))}
    if k == "list_add": return {"msg": lists.add(lists.split_items(a["item"]), a.get("list", "einkauf"))}
    if k == "list_clear": return {"msg": lists.clear(a.get("list", "einkauf"))}
    if k == "task_add" and a.get("t"): return {"msg": tasks.add(a["t"], a.get("mode", "night"))}
    if k == "task_cancel": return {"msg": tasks.cancel(str(a["id"]))}
    if k == "watch_remove": return {"msg": watch.remove(str(a["id"]))}
    if k == "place_remove": return {"msg": "Gelöscht." if location.remove_place(a["name"]) else "Nicht gefunden."}
    if k == "reminder_remove":
        from jarvis.core import scheduler
        try: scheduler.sched.remove_job(a["id"]); actions.log("Erinnerung", "gelöscht (Kontrollzentrum)"); return {"msg": "Erinnerung gelöscht."}
        except Exception: return {"msg": "Nicht gefunden."}
    if k == "place_reminder_remove":
        L = state.get("place_reminders", []) or []; L = [x for x in L if not (x["text"] == a["text"] and x["when"] == a["when"])]; state.put("place_reminders", L); return {"msg": "Gelöscht."}
    if k == "memory_delete":
        from jarvis.brain import knowledge
        p = (knowledge.ROOT / a["path"]).resolve()
        if knowledge.ROOT.resolve() not in p.parents or p.suffix != ".md": return {"msg": "Ungültig."}
        p.unlink(missing_ok=True); knowledge._git("add", "-A"); knowledge._git("commit", "-qm", f"vergessen (Kontrollzentrum): {p.stem}"); knowledge.reindex()
        actions.log("Gedächtnis", f"gelöscht: {p.stem}"); return {"msg": f"Vergessen: {p.stem}."}
    return {"msg": "Unbekannte Aktion."}
