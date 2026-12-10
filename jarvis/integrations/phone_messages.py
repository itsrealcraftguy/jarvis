"""Explizite Sprachnachrichten per FRITZ!Box an lokal freigegebene Kontakte."""
import os
import re

import httpx


_NAME = r"[a-zäöüß]+(?:[ -][a-zäöüß]+)*"
_COMMAND = re.compile(
    rf"(?:bitte +)?ruf(?:e)? +(?:(?:meinen?|den|die) +)?({_NAME}) +an"
    r"[, ]+und +sag(?:e)? +(?:ihm|ihr)(?:\s*[:,]\s*|\s+)(.+)",
    re.IGNORECASE | re.DOTALL,
)
_NEGATION = re.compile(r"(?:bitte +)?(?:nicht|nichts|nie|keinesfalls)\b", re.IGNORECASE)
_MOBILE = r"(?:15[0-9]{9}|160[0-8][0-9]{6}|1609[0-9]{7}|16[23][0-9]{7}|176[0-9]{8}|17[0-57-9][0-9]{7})"
MAX_MESSAGE = 350
PHONE_API = "http://127.0.0.1:8081/call_message"
RESULT = {
    "tariff": "Handyanrufe bleiben aus, bis die Handy-Flatrate eures FRITZ!Box-Anschlusses bestätigt ist. Als Alternative können Sie mir einen Auftrag für eine WhatsApp-Sprachnachricht geben.",
    "contact": "Für diesen Kontakt ist keine Handynummer für Anrufe freigegeben.",
    "example": "Sag zum Beispiel: „Ruf meinen Papa an und sag ihm, ich komme etwas später nach Hause.“",
    "message": f"Die Ansage darf höchstens {MAX_MESSAGE} Zeichen lang sein.",
    "busy": "Es läuft schon ein Anruf, Chef.",
    "unavailable": "Der Telefondienst ist gerade nicht erreichbar, Chef.",
    "audio": "Ich konnte die Ansage gerade nicht erstellen. Deshalb habe ich nicht angerufen.",
    "dial": "Die FRITZ!Box konnte den Anruf gerade nicht starten.",
    "uncertain": "Ich konnte nicht prüfen, ob der Anruf gestartet wurde.",
}


def parse(text: str) -> tuple[str, str] | None:
    match = _COMMAND.fullmatch(text.strip())
    if match is None:
        return None
    alias, message = match.groups()
    if _NEGATION.match(alias) or alias.casefold().split()[-1] in {"nicht", "nie", "keinesfalls"}:
        return None
    if _NEGATION.match(message.lstrip()):
        return alias.casefold(), ""
    return alias.casefold(), " ".join(message.strip(" „“”\"").split())


def mobile_number(value: str) -> str | None:
    value = re.sub(r"[ ()-]", "", value)
    if value.startswith("0049"):
        value = value[4:]
    elif value.startswith("+49"):
        value = value[3:]
    elif value.startswith("0"):
        value = value[1:]
    else:
        return None
    return "0" + value if re.fullmatch(_MOBILE, value) else None


def target(alias: str, message: str) -> tuple[str | None, str]:
    # Nur aktivieren, wenn die ausgehende Nummer und Wahlregeln am SIP-Gerät
    # auf einen Tarif mit Flatrate in deutsche Mobilnetze geprüft wurden.
    if os.environ.get("JARVIS_MOBILE_FLAT_CONFIRMED") != "1":
        return None, "tariff"
    if not re.fullmatch(_NAME, alias):
        return None, "contact"
    matches = []
    # Kommagetrennte Paare im lokalen /etc/jarvis/.env, etwa papa=<Handynummer>.
    for entry in os.environ.get("JARVIS_CALL_CONTACTS", "").split(","):
        name, sep, number = entry.partition("=")
        if sep and name.strip().casefold() == alias:
            matches.append(number)
    number = mobile_number(matches[0]) if len(matches) == 1 else None
    if not number:
        return None, "contact"
    if not re.search(r"\w", message):
        return None, "example"
    if len(message) > MAX_MESSAGE:
        return None, "message"
    return number, ""


def call(alias: str, message: str) -> str:
    _, problem = target(alias, message)
    if problem:
        return RESULT[problem]
    token = os.environ.get("INTERNAL_TOKEN")
    if not token:
        return RESULT["unavailable"]
    try:
        response = httpx.post(
            PHONE_API,
            json={"contact": alias, "message": message},
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx.Timeout(15, connect=2),
        )
        response.raise_for_status()
        result = response.json()
    except httpx.ConnectError:
        return RESULT["unavailable"]
    except (httpx.HTTPError, ValueError):
        return RESULT["uncertain"]
    if not isinstance(result, dict):
        return RESULT["uncertain"]
    if result.get("ok") is True:
        return f"Ich habe den Anruf bei {alias.title()} gestartet."
    return RESULT.get(result.get("error"), RESULT["uncertain"])
