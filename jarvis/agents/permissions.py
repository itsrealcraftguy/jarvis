"""Zentraler Berechtigungsmanager fuer Agenten. Jeder Agent hat feste Faehigkeiten; alles andere ist verboten.
Grundsatz: Agenten LESEN und DENKEN nur. Senden, Loeschen, PC steuern, Smart Home, Geld: nie ueber Agenten
(dafuer gibt es die normalen Befehle mit Ja-Rueckfrage). Einzelne Agenten lassen sich abschalten (state agent_off)."""
CAPS = {
    "web": "Internet durchsuchen",
    "memory_read": "Gedächtnis lesen",
    "mail_read": "Mail-Überschriften lesen (Absender, Betreff, Vorschau)",
    "calendar_read": "Kalender lesen",
    "system_read": "Status von Server, PC und Diensten lesen",
    "coding_read": "Codex-Sitzungen, Rückfragen und Limits lesen",
}
NEVER = ["Nachrichten oder Mails senden", "etwas löschen oder verschieben", "PC steuern (klicken, tippen, Programme)",
         "Licht/Smart Home schalten", "Bezahlen oder Einkaufen", "Anrufe tätigen"]
AGENT_CAPS = {
    "research": {"web"},
    "memory": {"memory_read"},
    "mail": {"mail_read"},
    "calendar": {"calendar_read"},
    "system": {"system_read"},
    "coding": {"coding_read"},
}


def _off() -> set:
    from jarvis.core import state
    return set(state.get("agent_off") or [])


def enabled(agent: str) -> bool:
    return agent in AGENT_CAPS and agent not in _off()


def set_enabled(agent: str, on: bool):
    from jarvis.core import state
    off = _off()
    off.discard(agent) if on else off.add(agent)
    state.put("agent_off", sorted(off))


def allowed(agent: str, cap: str) -> bool:
    return enabled(agent) and cap in AGENT_CAPS.get(agent, set())


def require(agent: str, cap: str):
    if not allowed(agent, cap):
        raise PermissionError(f"Agent {agent} darf nicht: {CAPS.get(cap, cap)}")


def table() -> list[dict]:
    off = _off()
    return [{"agent": a, "on": a not in off, "caps": [CAPS[c] for c in sorted(cs)]} for a, cs in AGENT_CAPS.items()]
