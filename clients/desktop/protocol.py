"""Wire contract for Jarvis Desktop v1. No platform dependencies."""

VERSION = 1
ACTIONS = frozenset({"open_app", "open_url", "volume", "media"})
MAX_TEXT = 4000


def hello(actions):
    return {"type": "desktop_hello", "actions": sorted(actions)}


def read_hello(message):
    if not isinstance(message, dict) or message.get("type") != "desktop_hello":
        raise ValueError("desktop_hello erwartet")
    actions = message.get("actions")
    if (not isinstance(actions, list) or len(actions) > len(ACTIONS)
            or any(not isinstance(action, str) or action not in ACTIONS for action in actions)):
        raise ValueError("Unbekannte Desktop-Aktion")
    return frozenset(actions)


def command_text(message):
    text = message.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
        raise ValueError(f"Text muss 1 bis {MAX_TEXT} Zeichen lang sein")
    return text.strip()
