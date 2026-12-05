"""Owner-controlled pause for ordinary automatic notifications."""
import re
import time

from jarvis.core import state

KEY = "focus_mode"


def parse(text):
    if re.fullmatch(r"fokus(?:-?modus)? (?:aus|beenden|stopp)", text):
        return "stop", 0
    if re.fullmatch(r"(?:fokus(?:-?modus)?(?: status)?|ist (?:der )?fokusmodus an)", text):
        return "status", 0
    match = re.fullmatch(r"(?:(?:start|starte|aktiviere) )?fokus(?:-?modus)?(?: (?:an|ein|zum lernen|zum zocken))?(?: (?:für )?(\d{1,3}) (minuten?|stunden?))?", text)
    if match:
        units = int(match[1]) * (60 if match[2].startswith("stunde") else 1) if match[1] else 60
        return "start", min(480, max(1, units))


def active():
    return state.get(KEY, {}).get("until", 0) > time.time()


def defer(text):
    if not active():
        return False
    queued = False

    def change(value):
        nonlocal queued
        if value.get("until", 0) > time.time():
            value["messages"] = (value.get("messages", []) + [text])[-30:]
            queued = True
        return value

    state.update(KEY, change, default={})
    return queued


def take(stop=False):
    messages = []

    def change(value):
        if stop or value.get("until", 0) <= time.time():
            messages.extend(value.pop("messages", []))
            value.pop("until", None)
        return value

    if stop or state.get(KEY, {}).get("messages") and not active():
        state.update(KEY, change, default={})
    return messages


def summary(messages):
    if not messages:
        return ""
    lines = "\n".join(f"• {' '.join(message.split())[:260]}" for message in messages[-8:])
    return f"Im Fokus gesammelt ({len(messages)}):\n{lines}"


def restore(messages):
    state.update(KEY, lambda value: {**value, "messages": (messages + value.get("messages", []))[-30:]},
                 default={})


def command(action, minutes):
    if action == "start":
        state.update(KEY, lambda value: {**value, "until": time.time() + minutes * 60}, default={})
        return f"Fokus für {minutes} Minuten an. Normale Meldungen sammle ich, dringende kommen durch."
    if action == "stop":
        digest = summary(take(stop=True))
        return "Fokus ist aus." + ("\n\n" + digest if digest else "")
    value = state.get(KEY, {})
    left = max(0, int((value.get("until", 0) - time.time() + 59) // 60))
    return (f"Fokus läuft noch etwa {left} Minuten. {len(value.get('messages', []))} Meldungen gesammelt."
            if left else "Fokus ist aus.")


def deliver():
    from jarvis.core import notify
    messages = take()
    if not messages:
        return
    try:
        if notify.text("Fokus beendet.\n\n" + summary(messages), urgent=True):
            return
    except Exception:
        pass
    restore(messages)
