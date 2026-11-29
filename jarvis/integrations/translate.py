"""Live-Dolmetscher: "uebersetz fuer mich ins Englische" -> 10 Min lang wird jede Aeusserung in der App uebersetzt
(Deutsch -> Zielsprache, andere Sprache -> Deutsch) und in der Konrad-Stimme gesprochen."""
import re, time
from jarvis.core import state
LANGS = {"englisch": ("en", "Englisch"), "englische": ("en", "Englisch"), "französisch": ("fr", "Französisch"), "französische": ("fr", "Französisch"),
         "spanisch": ("es", "Spanisch"), "spanische": ("es", "Spanisch"), "italienisch": ("it", "Italienisch"), "italienische": ("it", "Italienisch"),
         "türkisch": ("tr", "Türkisch"), "türkische": ("tr", "Türkisch"), "polnisch": ("pl", "Polnisch"), "polnische": ("pl", "Polnisch"),
         "kroatisch": ("hr", "Kroatisch"), "kroatische": ("hr", "Kroatisch"), "griechisch": ("el", "Griechisch"), "griechische": ("el", "Griechisch"),
         "niederländisch": ("nl", "Niederländisch"), "niederländische": ("nl", "Niederländisch"), "portugiesisch": ("pt", "Portugiesisch"), "portugiesische": ("pt", "Portugiesisch"),
         "russisch": ("ru", "Russisch"), "russische": ("ru", "Russisch"), "ukrainisch": ("uk", "Ukrainisch"), "ukrainische": ("uk", "Ukrainisch"), "arabisch": ("ar", "Arabisch"), "arabische": ("ar", "Arabisch"),
         "japanisch": ("ja", "Japanisch"), "japanische": ("ja", "Japanisch"), "chinesisch": ("zh", "Chinesisch"), "chinesische": ("zh", "Chinesisch")}
WIN = 600

def parse(t: str):
    if re.search(r"(übersetz\w*|dolmetsch\w*)\s*(modus)?\s*(aus|stopp|stop|beenden|ende)|(hör|hoer) auf zu übersetzen|fertig mit übersetzen", t): return ("stop",)
    m = re.search(r"(?:übersetz\w*|dolmetsch\w*)(?:\s+\w+){0,4}?\s+(?:ins|auf|nach|in)\s+(\w+)", t)
    if m and m.group(1) in LANGS: return ("start",) + LANGS[m.group(1)]
    return None

def start(code: str, name: str): state.put("translate", {"code": code, "name": name, "until": time.time() + WIN})
def stop(): state.put("translate", None)
def active() -> dict | None:
    s = state.get("translate")
    return s if s and time.time() < s.get("until", 0) else None
def touch():
    s = active()
    if s: s["until"] = time.time() + WIN; state.put("translate", s)

async def translate(text: str, src: str, s: dict) -> str:
    """Deutsch -> Zielsprache, sonst -> Deutsch. Nur die Uebersetzung, sprechbar."""
    from jarvis.brain import claude_bridge
    to = "Deutsch" if src != "de" else s["name"]
    prompt = f"Übersetze den folgenden Satz natürlich und umgangssprachlich ins {to}. Antworte NUR mit der Übersetzung, ohne Anführungszeichen oder Erklärungen.\n\n{text}"
    try: out, _ = await claude_bridge.ask(prompt, context="", effort="low"); return (out or "").strip().strip('„“"')
    except Exception:
        from jarvis.brain import gemini_chat
        return ((await gemini_chat.ask(prompt)) or "").strip()
