"""Die Spezial-Agenten. Jeder sammelt NUR mit seinen Rechten echte Daten (gather) und laesst sie dann von der KI
auswerten - ohne Jarvis' Werkzeuge (ask_guest), damit kein Agent heimlich mehr darf als erlaubt."""
import asyncio, datetime as dt, json, time, zoneinfo
from dataclasses import dataclass, field

from jarvis.agents import permissions as P

TZ = zoneinfo.ZoneInfo("Europe/Berlin")


@dataclass
class Agent:
    key: str
    name: str
    emoji: str
    job: str                               # wofuer der Teamleiter ihn einsetzt
    caps: set = field(default_factory=set)

    async def gather(self, task: str) -> str:
        return ""


def _cut(s: str, n: int = 6000) -> str:
    return s if len(s) <= n else s[:n] + " …"


class Research(Agent):
    async def gather(self, task):
        P.require(self.key, "web")
        return ""                          # Websuche macht die KI selbst (web_search=True)


class Memory(Agent):
    async def gather(self, task):
        P.require(self.key, "memory_read")
        from jarvis.brain import knowledge
        return await asyncio.to_thread(knowledge.search, task, 8, 5000)


class Mail(Agent):
    async def gather(self, task):
        P.require(self.key, "mail_read")
        from jarvis.integrations import mailcenter
        msgs = await asyncio.to_thread(mailcenter._fetch, 14, 60)
        rows = []
        for m in msgs[:60]:
            h = {x["name"].lower(): x["value"] for x in (m.get("payload") or {}).get("headers", [])}
            unread = "UNREAD" in (m.get("labelIds") or [])
            rows.append(f"- {'[NEU] ' if unread else ''}{h.get('date', '')[:22]} | {h.get('from', '')[:60]} | {h.get('subject', '')[:100]} | {(m.get('snippet') or '')[:140]}")
        try:
            from jarvis.integrations import imapmail
            for x in await asyncio.to_thread(imapmail.all_unread, 20):
                rows.append(f"- [NEU, {x['account']}] {x.get('date', '')[:22]} | {x.get('from', '')[:60]} | {x.get('subject', '')[:100]}" if "error" not in x else f"- ({x['account']}: nicht erreichbar)")
        except Exception:
            pass
        return _cut("Posteingang, letzte 14 Tage (nur Überschriften und Vorschau):\n" + "\n".join(rows))


class Calendar(Agent):
    async def gather(self, task):
        P.require(self.key, "calendar_read")
        from jarvis.integrations import google
        now = dt.datetime.now(TZ)
        ev = await asyncio.to_thread(google.events, now - dt.timedelta(days=1), now + dt.timedelta(days=14))
        rows = []
        for e in ev[:60]:
            st = (e.get("start") or {}); rows.append(f"- {st.get('dateTime') or st.get('date')}: {e.get('summary', '(ohne Titel)')[:100]}")
        return "Kalender (gestern bis +14 Tage):\n" + ("\n".join(rows) or "keine Termine")


class System(Agent):
    async def gather(self, task):
        P.require(self.key, "system_read")
        from jarvis.core import devices, state
        try:
            from jarvis.core.app import CLIENTS
            clients = dict(CLIENTS)
        except Exception:
            clients = {}
        d = await asyncio.to_thread(devices.collect, clients)
        red = state.get("red_alert") or []
        return _cut("Geräte/Dienste:\n" + json.dumps(d, ensure_ascii=False, default=str)[:5000] + "\nRote Warnungen: " + json.dumps(red, ensure_ascii=False))


class Coding(Agent):
    async def gather(self, task):
        P.require(self.key, "coding_read")
        from jarvis.core import state
        from jarvis.integrations import coding
        qs = coding.open_questions()
        c = state.get("coding") or {}
        return _cut("Offene Codex-Rückfragen:\n" + json.dumps(qs, ensure_ascii=False)[:3000] +
                    "\nLimit-Stand: " + json.dumps(c.get("limit") or {}, ensure_ascii=False) +
                    "\nLetzte Ereignisse: " + json.dumps((c.get("events") or [])[-10:], ensure_ascii=False, default=str)[:2000])


AGENTS = {a.key: a for a in [
    Research("research", "Recherche-Agent", "🔎", "Fakten, Preise, Neuigkeiten, Vergleiche aus dem Internet", {"web"}),
    Memory("memory", "Gedächtnis-Agent", "🧠", "was Jarvis über den Chef, seine Projekte, Vorlieben und frühere Gespräche weiß", {"memory_read"}),
    Mail("mail", "Mail-Agent", "✉️", "Posteingang auswerten: Wichtiges, Fristen, offene Antworten", {"mail_read"}),
    Calendar("calendar", "Kalender-Agent", "📅", "Termine, freie Zeiten, Überschneidungen", {"calendar_read"}),
    System("system", "System-Agent", "🖥️", "Zustand von Server, PC, Diensten, Warnungen", {"system_read"}),
    Coding("coding", "Coding-Agent", "💻", "Stand der Codex-Programmier-Sitzungen, Rückfragen, Limits", {"coding_read"}),
]}
assert all(a.caps == P.AGENT_CAPS[k] for k, a in AGENTS.items())
