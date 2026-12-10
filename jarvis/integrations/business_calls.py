"""Recherchiert Betriebe und bindet eine Anruffreigabe an genau einen Vorschlag."""
import asyncio
import datetime as dt
import json
import os
import re
import secrets
import time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from jarvis.brain import codex_bridge


_PLAIN_CALL = re.compile(r"(?:bitte\s+)?(?:ruf(?:e)?\s+.+?\s+an\b|(?:reservier(?:e)?|buch(?:e)?|miet(?:e)?)\b.*\b(?:tisch|zimmer|restaurant|hotel)\b)", re.I)
_REPLY = re.compile(r"(anruf\s+freigeben|telefonantwort|reservierung\s+bestätigen|anruf\s+abbrechen)\s+(\d{6})(?:[, :]\s*(.+))?", re.I | re.S)
_pending = None
PHONE = "http://127.0.0.1:8081"
COUNTRIES = {"de": "Deutschland", "it": "Italien"}
SENSITIVE = re.compile(r"\b(?:passwort|zugangscode|sicherheitscode|kreditkarte|kartennummer|iban|cvv|password|carta di credito|codice di sicurezza)\b|(?:[0-9][ -]?){12}", re.I)
COMMIT = re.compile(r"\b(?:ich bestätige|wir bestätigen|ich akzeptiere|wir akzeptieren|bitte (?:buchen|reservieren|bestätigen)|confermo|accetto|proceda|la prego di confermare)\b", re.I)


def command(text: str):
    text = text.strip().rstrip(".!")
    if match := _REPLY.fullmatch(text):
        return "reply", *match.groups()
    if _PLAIN_CALL.match(text) and not re.search(r"\b(?:nicht|keinesfalls)\s+an\b", text, re.I):
        return "search", text
    return None


def verified_tariff(country: str) -> bool:
    # Nur Länder eintragen, deren normale Festnetznummern auf der ausgehenden
    # FRITZ!Box-Leitung ohne Zusatzkosten erreichbar sind.
    confirmed = os.environ.get("JARVIS_BUSINESS_LANDLINE_COUNTRIES", "").lower().split(",")
    return country in COUNTRIES and country in {item.strip() for item in confirmed}


def landline(value: str, country: str) -> str | None:
    value = re.sub(r"[ ()./-]", "", value)
    if value.startswith("00"):
        value = "+" + value[2:]
    if country == "de":
        if value.startswith("0"):
            value = "+49" + value[1:]
        # 032, 0700, 0800, 0900, Auskunft, Mobilfunk und Dienstenummern ausschließen.
        if re.fullmatch(r"\+49[2-9][0-9]{5,11}", value) and not value.startswith(("+4932", "+49700", "+49800", "+49900")):
            return value
    if country == "it" and re.fullmatch(r"\+390[1-9][0-9]{4,9}", value):
        return value
    return None


def code() -> str:
    return f"{secrets.randbelow(900000) + 100000:06d}"


def fields(data: dict) -> dict:
    if not isinstance(data, dict):
        raise ValueError("Format des Vorschlags")
    keys = {"name": 100, "country": 2, "phone": 50, "url": 500, "purpose": 280, "details": 400,
            "kind": 15, "summary": 350}
    result = {}
    for key, limit in keys.items():
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(key)
        result[key] = " ".join(value.split())
    if result["kind"] not in {"hotel", "restaurant", "appointment", "info"}:
        raise ValueError("kind")
    for key in ("purpose", "details", "summary"):
        if SENSITIVE.search(result[key]) or COMMIT.search(result[key]):
            raise ValueError(key)
    url = urlsplit(result["url"])
    if url.scheme != "https" or not url.hostname or "." not in url.hostname or url.username or url.password:
        raise ValueError("url")
    number = landline(result["phone"], result["country"])
    if number is None:
        raise ValueError("phone")
    result["phone"] = number
    return result


def model_json(raw: str) -> dict:
    raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw.strip(), flags=re.I)
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Antwortformat")
    return data


async def prepare(request: str) -> str:
    global _pending
    revision = object()
    _pending = (None, 0, revision)
    today = dt.datetime.now(ZoneInfo("Europe/Berlin")).date()
    system = f"""Du bereitest einen Anruf bei einem Betrieb vor. Heute ist {today}. Kein Anruf, keine Buchung.
Fehlen für Hotel Anreise, Abreise oder Nächte und Personenzahl, frage danach. Für Tischreservierungen
brauche Ort oder Betrieb, Datum, Uhrzeit und Anzahl. Für Termine bei Betrieben brauche auch den
gewünschten Zeitraum und die Leistung. Für Auskünfte reicht ein konkretes Anliegen.
Bei fehlenden Daten antworte ausschließlich als JSON {{"question":"kurze deutsche Rückfrage"}}.
Sonst nutze die Websuche und finde genau einen passenden Betrieb in Deutschland oder Italien.
Nutze ausschließlich eine auf der offiziellen Seite veröffentlichte Festnetznummer des Betriebs.
Italienische Vorwahl: +39 mit folgender Null. Nummer, Datum, Budget und andere Daten nie erfinden.
Antwortformat ausschließlich JSON mit name, country (de oder it), phone, url (offizielle Seite mit
Telefonnummer), kind (hotel, restaurant, appointment oder info), purpose (kurzes Anliegen in de für Deutschland
oder it für Italien), details (nur vom Nutzer genannte Fakten, ebenso de oder it), summary
(deutsche Zusammenfassung von Anliegen, Datum, Uhrzeit und Personenzahl, soweit angegeben). Formuliere als
Frage nach Verfügbarkeit, ohne Zusage. Keine Zahlungsdaten, keine Zugangsdaten, keine Namen von
Reisenden. Bei Problemen nutze question."""
    try:
        data = model_json(await codex_bridge.ask_guest(request[:700], system, timeout=40))
        if isinstance(question := data.get("question"), str) and question.strip():
            return question[:300] + "\nSchreib den Auftrag mit den fehlenden Angaben noch einmal."
        plan = fields(data)
    except (RuntimeError, ValueError):
        return "Ich konnte gerade keinen Betrieb mit einer passenden Festnetznummer auf seiner offiziellen Website finden."
    if _pending is None or _pending[2] is not revision:
        return "Für den Anruf ist inzwischen ein neuerer Vorschlag angefragt worden."
    proposal = f"{plan['name']} · {plan['phone']}\n{plan['summary']}\n{plan['url']}"
    if not verified_tariff(plan["country"]):
        return proposal + f"\nDer Anruf bleibt aus, bis Festnetzanrufe nach {COUNTRIES[plan['country']]} im Tarif bestätigt sind."
    pin = code()
    _pending = (pin, time.monotonic() + 300, plan)
    return proposal + f"\nZum Starten innerhalb von fünf Minuten: Anruf freigeben {pin}"


async def phone_post(path: str, payload: dict):
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(PHONE + path, json=payload, headers={"Authorization": "Bearer " + os.environ["INTERNAL_TOKEN"]})
        return response.raise_for_status().json()


async def reply(action: str, pin: str, text: str | None) -> str:
    global _pending
    action = action.casefold()
    if action == "anruf freigeben":
        if not _pending or _pending[0] != pin or _pending[1] < time.monotonic():
            return "Die Anruffreigabe passt nicht oder ist abgelaufen."
        _, _, plan = _pending
        _pending = None
        try:
            status = await phone_post("/business_call", plan)
        except httpx.HTTPError:
            return "Ich konnte nicht prüfen, ob der Anruf gestartet wurde."
        return {
            "": f"Anruf bei {plan['name']} gestartet. Rückfragen schicke ich Ihnen in den Chat.",
            "tariff": "Für diesen Festnetzanschluss ist der Tarif noch nicht freigegeben.",
            "busy": "Die Telefonleitung ist gerade belegt.",
        }.get(status.get("error"), "Ich konnte den Anruf gerade nicht starten.")
    if action == "anruf abbrechen" and _pending and _pending[0] == pin:
        _pending = None
        return "Anrufvorschlag gelöscht."
    try:
        status = await phone_post("/business_reply", {"action": action, "pin": pin, "text": (text or "")[:350]})
    except httpx.HTTPError:
        return "Der Telefondienst ist gerade nicht erreichbar."
    return "An den laufenden Anruf übergeben." if status.get("ok") else "Zu diesem Code wartet gerade kein Anruf auf Ihre Antwort."
