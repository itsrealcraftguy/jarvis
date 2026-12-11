"""Interactive Timeline: alles Wichtige chronologisch aus den ECHTEN Protokollen (nichts geschaetzt, nichts erfunden).
Quellen: Aktionsprotokoll (actions.jsonl), Chatverlauf (chat-history), Gedaechtnis (git-Historie), Auftraege, Codex-Rueckfragen."""
import datetime as dt, json, time, zoneinfo

from jarvis.core import state
from jarvis.core.config import DATA

TZ = zoneinfo.ZoneInfo("Europe/Berlin")
DEV = {"whatsapp": "WhatsApp", "telegram": "Telegram", "app": "App", "pc": "PC", "echo": "Echo", "phone": "Telefon", "web": "Web"}


def _ev(ts, kind, title, detail="", source=""):
    return {"ts": float(ts), "kind": kind, "title": str(title)[:200], "detail": str(detail or "")[:600], "source": source}


def _actions(cut):
    out = []
    try:
        for l in (DATA / "actions.jsonl").read_text().splitlines():
            try: d = json.loads(l)
            except ValueError: continue
            if d.get("ts", 0) >= cut: out.append(_ev(d["ts"], "aktion", f"{d.get('k', 'Aktion')}: {d.get('d', '')}", source="Aktionsprotokoll"))
    except OSError: pass
    return out


def _chats(cut):
    out, day = [], dt.datetime.fromtimestamp(cut, TZ).date()
    for f in sorted((DATA / "chat-history").glob("????-??-??.jsonl")):
        try:
            if dt.date.fromisoformat(f.stem) < day: continue
        except ValueError: continue
        for l in f.read_text().splitlines():
            try: d = json.loads(l); ts = dt.datetime.fromisoformat(d["at"]).timestamp()
            except (ValueError, KeyError): continue
            if ts < cut: continue
            dev = DEV.get(d.get("dev"), d.get("dev") or "")
            if d.get("user"): out.append(_ev(ts, "gespräch", d["user"], d.get("jarvis") or "", f"Sie · {dev}"))
            elif d.get("jarvis"): out.append(_ev(ts, "meldung", d["jarvis"].split("\n", 1)[0], d["jarvis"], f"Jarvis · {dev}"))
    return out


def _memory(days):
    out = []
    try:
        from jarvis.brain import knowledge
        for x in knowledge.timeline(days, limit=200):
            ts = dt.datetime.strptime(x["when"], "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp()
            out.append(_ev(ts, "gedächtnis", f"{x['kind']}: {x['what']}", source="Gedächtnis"))
    except Exception: pass
    return out


def _tasks(cut):
    out = []
    for x in state.get("tasks", []) or []:
        if float(x.get("created", 0)) >= cut: out.append(_ev(x["created"], "auftrag", f"Auftrag {x['id']} erteilt: {x['t']}", source="Aufträge"))
        if float(x.get("finished", 0) or 0) >= cut:
            out.append(_ev(x["finished"], "auftrag", f"Auftrag {x['id']} {x['status']}", x.get("result") or "", "Aufträge"))
    return out


def _coding(cut):
    out = []
    for q in (state.get("coding") or {}).get("q", []) or []:
        if float(q.get("t", 0)) >= cut:
            out.append(_ev(q["t"], "codex", f"Rückfrage {q['project']}: {q['text'][:120]}", f"Status: {q.get('status', '')}", "Codex"))
    return out


def events(days: int = 7, limit: int = 2500) -> list[dict]:
    days = max(1, min(60, int(days))); cut = time.time() - days * 86400
    ev = _actions(cut) + _chats(cut) + _memory(days) + _tasks(cut) + _coding(cut)
    ev.sort(key=lambda e: -e["ts"])
    return ev[:limit]
