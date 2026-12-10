"""Notbetrieb Stufe 1: Gemini Flash (kostenloses API-Kontingent), wenn ChatGPT nicht verfuegbar ist.
Klueger als das lokale Modell, aber ohne Werkzeuge (kein Kalender, keine Mails, keine Websuche)."""
import logging, os
from pathlib import Path
import httpx
log = logging.getLogger("jarvis.gemini_chat")
MODELS = ["gemini-3.8-flash", "gemini-flash-latest"]
NOTE = ("\n\nNOTBETRIEB: Du laeufst gerade als Ersatz ohne Werkzeuge. Du kannst NICHT in Kalender, Mails, Schule, WhatsApp oder das Web schauen und nichts ausfuehren. "
        "Erfinde keine Termine, Nachrichten oder Erledigungen. Behaupte nie, etwas getan, gesendet oder gratuliert zu haben. Wenn eine Frage solche Daten braucht, sag kurz, dass das gerade nicht geht.")

def available() -> bool: return bool(os.environ.get("GEMINI_API_KEY"))

def _system() -> str:
    try: s = (Path(__file__).parent / "system_prompt.md").read_text()
    except Exception: s = "Du bist Jarvis, ein lockerer Assistent. Du siezt den Nutzer und nennst ihn Chef."
    return s.split("\n\nWerkzeuge:")[0] + NOTE

async def ask(prompt: str, images=None, timeout: float = 25) -> str | None:
    parts = [{"inline_data": {"mime_type": mt, "data": b64}} for mt, b64 in (images or [])] + [{"text": prompt[-12000:]}]
    body = {"system_instruction": {"parts": [{"text": _system()}]}, "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"thinkingConfig": {"thinkingBudget": 0}, "maxOutputTokens": 700, "temperature": 0.6}}
    async with httpx.AsyncClient(timeout=timeout) as c:
        for m in MODELS:
            try:
                r = await c.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", params={"key": os.environ.get("GEMINI_API_KEY", "")}, json=body)
                j = r.json(); txt = "".join(p.get("text", "") for p in ((j.get("candidates") or [{}])[0].get("content", {}).get("parts") or [])).strip()
                if txt: return txt
                log.warning("gemini %s: %s", m, str(j.get("error", {}).get("message", ""))[:100])
            except Exception as e: log.warning("gemini %s: %s", m, type(e).__name__)
    return None
