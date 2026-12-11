"""Anrufbeantworter der Jarvis-Nummer: fremde Anrufer (Call Guard) duerfen nach dem Ton eine Nachricht hinterlassen.
Nur lokal abgeschrieben (kein ChatGPT), nur der Text wird gespeichert und an den Chef gemeldet, das Audio wird verworfen.
Gesperrte Nummern und Dauer-Anrufer bekommen keinen Anrufbeantworter. Abfrage/Schalter per Sprache (handle)."""
import json, re, time

import numpy as np

from jarvis.core.config import DATA

F = DATA / "voicemail.json"
KEEP = 50
SR = 16000
ANSAGE = ("Hallo, hier ist Jarvis, der persönliche Assistent meines Besitzers. Ich spreche ausschließlich mit ihm. "
          "Sie können nach dem Ton eine Nachricht hinterlassen, ich gebe sie weiter.")
DANKE = "Danke, ich gebe Ihre Nachricht weiter. Auf Wiederhören."


def _load() -> list:
    try: return json.loads(F.read_text())
    except (OSError, ValueError): return []


def _save(items: list):
    F.parent.mkdir(parents=True, exist_ok=True)
    tmp = F.with_suffix(".tmp"); tmp.write_text(json.dumps(items[-KEEP:], ensure_ascii=False)); tmp.replace(F)


def enabled() -> bool:
    from jarvis.core import state
    return state.get("voicemail_on", True) is not False


def take_test() -> bool:
    """Einmaliger Testmodus: der naechste Anruf des Chefs geht auf den Anrufbeantworter."""
    from jarvis.core import state
    if time.time() < float(state.get("voicemail_test_until", 0) or 0):
        state.put("voicemail_test_until", 0); return True
    return False


def set_enabled(on: bool):
    from jarvis.core import state
    state.put("voicemail_on", bool(on))


def save(caller: str, text: str, seconds: float) -> dict:
    e = {"t": time.time(), "caller": caller or "unterdrückte Nummer", "text": (text or "").strip()[:1500],
         "sec": round(float(seconds), 1), "new": True}
    items = _load(); items.append(e); _save(items)
    return e


def recent(n: int = 5) -> list:
    return _load()[-n:]


def notice(e: dict) -> str:
    when = time.strftime("%H:%M", time.localtime(e["t"]))
    body = f"„{e['text']}“" if e["text"] else "(nichts Verständliches gesagt)"
    return f"📼 Anrufbeantworter: {e['caller']} um {when} ({int(e['sec'])} s): {body}"


def beep_pcm(freq: float = 1000.0, sec: float = 0.35) -> bytes:
    t = np.arange(int(SR * sec)) / SR
    env = np.minimum(1.0, np.minimum(t, sec - t) / 0.01)            # weiche Flanken, kein Knacken
    return (9000 * env * np.sin(2 * np.pi * freq * t)).astype(np.int16).tobytes()


def _ago(ts: float) -> str:
    d = time.time() - ts
    if d < 3600: return f"vor {max(1, int(d // 60))} Min"
    if d < 86400: return "heute " + time.strftime("%H:%M", time.localtime(ts))
    return time.strftime("%d.%m. %H:%M", time.localtime(ts))


def handle(t: str):
    """Sprachbefehle: Anrufbeantworter an/aus, abhoeren, loeschen. -> Antworttext oder None."""
    if not re.search(r"anrufbeantworter|\bab\b.*\bnachrichten\b.*\btelefon|jarvis[- ]?mailbox", t):
        return None
    if re.search(r"\b(test\w*|probier\w*|ausprobier\w*)\b", t):
        from jarvis.core import state
        state.put("voicemail_test_until", time.time() + 300)
        return ("Testmodus an, Chef: Rufen Sie mich in den nächsten 5 Minuten an, dann behandle ich Sie einmal wie einen "
                "fremden Anrufer und Sie landen auf dem Anrufbeantworter. Danach ist alles wieder normal.")
    if re.search(r"\b(aus|ausschalten|abschalten|deaktivier\w*)\b", t) and not re.search(r"\bwas\b|\bwer\b", t):
        set_enabled(False)
        return "Anrufbeantworter ist aus, Chef. Fremde Anrufer bekommen wieder nur die kurze Absage vom Call Guard."
    if re.search(r"\b(an|ein|einschalten|anschalten|aktivier\w*)\b", t) and not re.search(r"\bwas\b|\bwer\b|\bauf dem\b", t):
        set_enabled(True)
        return "Anrufbeantworter ist an, Chef. Fremde Anrufer können nach dem Ton eine Nachricht hinterlassen; ich schicke Ihnen den Text."
    if re.search(r"(lösch|leer)", t):
        _save([]); return "Der Anrufbeantworter ist leer, Chef."
    items = _load()
    if not items:
        return "Auf dem Anrufbeantworter ist nichts, Chef." + ("" if enabled() else " Er ist gerade auch ausgeschaltet.")
    new = [e for e in items if e.get("new")]
    show = new or items[-3:]
    parts = [f"{e['caller']} {_ago(e['t'])}: „{e['text'] or '(nichts Verständliches)'}“" for e in show[-5:]]
    for e in items: e["new"] = False
    _save(items)
    head = f"{len(new)} neue Nachricht{'en' if len(new) != 1 else ''}" if new else "Keine neuen Nachrichten, die letzten"
    return f"{head} auf dem Anrufbeantworter, Chef. " + " · ".join(parts)
