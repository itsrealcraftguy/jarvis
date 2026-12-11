"""Mission Control: alles, was Jarvis gerade tut, geplant hat oder wovon er blockiert ist (nur echte Daten).
Aktionen: Auftrag abbrechen / pausieren / fortsetzen (nur wartende lassen sich pausieren), Timer/Wecker/Erinnerung loeschen."""
import datetime as dt, json, time, zoneinfo

from jarvis.core import state
from jarvis.core.config import DATA

TZ = zoneinfo.ZoneInfo("Europe/Berlin")
KIND = {"timer": "Timer", "wecker": "Wecker", "erinnerung": "Erinnerung"}


def _tasks() -> list[dict]:
    from jarvis.core import tasks
    out = []
    for x in tasks._all()[-25:]:
        if x["status"] in ("fertig", "fehler", "abgebrochen") and time.time() - float(x.get("finished", x.get("created", 0)) or 0) > 3 * 86400: continue
        out.append({"id": x["id"], "text": x["t"][:200], "mode": "Nacht" if x.get("mode") == "night" else "sofort", "status": x["status"],
                    "created": x.get("created"), "started": x.get("started"), "finished": x.get("finished"),
                    "result": (x.get("result") or x.get("error") or "")[:300]})
    return sorted(out, key=lambda t: ({"läuft": 0, "wartet": 1, "pausiert": 2}.get(t["status"], 3), -(t["created"] or 0)))


def _jobs() -> tuple[list, list]:
    from jarvis.core import scheduler
    mine, system = [], []
    if not scheduler.sched: return mine, system
    for j in scheduler.sched.get_jobs():
        nxt = j.next_run_time.astimezone(TZ).isoformat() if j.next_run_time else None
        if j.func is scheduler.fire:
            mine.append({"id": j.id, "kind": KIND.get(j.args[1], j.args[1]), "text": (j.args[0] or "")[:120], "next": nxt})
        else:
            name = getattr(j.func, "__name__", str(j.id)).strip("_").replace("_job", "").replace("_", " ")
            system.append({"id": j.id, "name": name, "next": nxt, "trigger": str(j.trigger)[:60]})
    return sorted(mine, key=lambda x: x["next"] or ""), sorted(system, key=lambda x: x["next"] or "")


def _waiting() -> list[dict]:
    out = []
    from jarvis.core import confirm
    if confirm.pending_text(): out.append({"kind": "Rückfrage", "text": confirm.pending_text()[:300], "answer": True})
    try:
        from jarvis.integrations import coding
        for q in coding.open_questions():
            out.append({"kind": f"Codex · {q['project']}", "text": q["text"][:300], "hint": f"Antwort: „Codex {q['n']}: …“", "options": q.get("options", [])})
    except Exception: pass
    return out


def _blocked() -> list[dict]:
    out = []
    try:
        from jarvis.brain import codex_bridge
        lt = codex_bridge.limit_text()
        if lt: out.append({"name": "ChatGPT", "text": lt})
    except Exception: pass
    try:
        lim = (state.get("coding") or {}).get("limit") or {}
        if lim and not lim.get("done") and lim.get("resets_at"):
            out.append({"name": "Codex", "text": f"{lim.get('window', 'Limit')} bis {dt.datetime.fromtimestamp(float(lim['resets_at']), TZ):%d.%m. %H:%M}, danach setze ich die Sitzungen fort"})
    except Exception: pass
    try:
        wd = json.loads((DATA / "wd.json").read_text())
        for n, b in (wd.get("bad") or {}).items():
            if n != "ChatGPT" and b.get("n", 0) >= 2: out.append({"name": n, "text": b.get("err", "")})
    except Exception: pass
    return out


def _agents() -> list[dict]:
    try:
        from jarvis.agents import team
        from jarvis.agents.specialists import AGENTS
    except Exception:
        return []
    out = []
    for r in team.recent(8):
        if r["status"] in ("fertig", "fehler", "abgebrochen") and time.time() - float(r.get("finished") or r["created"]) > 3 * 86400: continue
        out.append({"id": r["id"], "task": r["task"][:200], "status": r["status"], "created": r["created"], "finished": r.get("finished"),
                    "result": (r.get("result") or "")[:3000], "log": (r.get("log") or [])[-12:],
                    "steps": [{"agent": s["agent"], "name": AGENTS[s["agent"]].name, "emoji": AGENTS[s["agent"]].emoji, "task": s["task"][:200],
                               "status": s.get("status"), "result": (s.get("result") or "")[:1500]} for s in r.get("steps") or [] if s["agent"] in AGENTS]})
    return out


def overview() -> dict:
    mine, system = _jobs()
    return {"agents": _agents(), "tasks": _tasks(), "jobs": mine, "system": system, "waiting": _waiting(), "blocked": _blocked(), "t": time.time()}


def act(body: dict) -> dict:
    from jarvis.core import tasks, scheduler
    kind, ref = body.get("action"), str(body.get("id", ""))
    if kind == "task_cancel": return {"ok": True, "msg": tasks.cancel(ref)}
    if kind == "agent_cancel":
        from jarvis.agents import team
        return {"ok": True, "msg": team.cancel(int(ref)) if ref.isdigit() else "Unbekannter Auftrag."}
    if kind in ("task_pause", "task_resume"):
        L = tasks._all(); x = next((y for y in L if str(y["id"]) == ref), None)
        if not x: return {"ok": False, "msg": "Auftrag nicht gefunden."}
        if kind == "task_pause":
            if x["status"] != "wartet": return {"ok": False, "msg": "Pausieren geht nur bei wartenden Aufträgen. Laufende lassen sich nur abbrechen."}
            x["status"] = "pausiert"; tasks._save(L); return {"ok": True, "msg": f"Auftrag {ref} pausiert."}
        if x["status"] != "pausiert": return {"ok": False, "msg": "Der Auftrag ist nicht pausiert."}
        x["status"] = "wartet"; tasks._save(L)
        if x.get("mode") == "now":
            import asyncio
            try: asyncio.get_running_loop().create_task(tasks._run_one(x["id"]))
            except RuntimeError: pass
        return {"ok": True, "msg": f"Auftrag {ref} fortgesetzt."}
    if kind == "job_cancel":
        j = scheduler.sched.get_job(ref) if scheduler.sched else None
        if not j or j.func is not scheduler.fire: return {"ok": False, "msg": "Nur Timer, Wecker und Erinnerungen lassen sich hier löschen."}
        j.remove(); return {"ok": True, "msg": "Gelöscht."}
    return {"ok": False, "msg": "Unbekannte Aktion."}
