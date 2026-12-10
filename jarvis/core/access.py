"""Modi & Rechte: wer spricht gerade, und was darf diese Person?
- boss: alles
- familie (per Stimme erkannt, vom Chef benannt): allgemeine Fragen, Wetter, Uhrzeit, Licht, Musik, Timer, Bus & Bahn, Ferien
- gast (unbekannte Stimme / Gastmodus): allgemeine Fragen, Wetter, Uhrzeit, Bus & Bahn, Ferien
Nie fuer andere: Termine, Mails, Nachrichten/WhatsApp, Standort, Codes, Noten, Geld, Gesundheit, Listen, Erinnerungen,
Auftraege, PC-Steuerung, Gedaechtnis, Status. ChatGPT laeuft fuer sie OHNE Werkzeuge und ohne Wissensspeicher."""
import os, re
from jarvis.core import state
def _owner() -> str: return os.environ.get("OWNER_NAME", "meinem Besitzer")

PRIVATE = re.compile(r"termin|kalender|mail|nachricht|whatsapp|schreib\w*\s+(an|dem|der|den|ihm|ihr|mama|papa|oma|opa)\b|\bsend\w*\s+(an|dem|der|den)|antwort\w* (an|auf)|ruf\w* .{0,20}an|anruf|kontakt|standort|wo bin|wo ist (der |die )?boss|"
                     r"bestätigungscode|verifizierungs|code (aus|von|in)|passwort|pin\b|note[n]?\b|schnitt|geld|ausgab|ausgegeben|taschengeld|gesund|geschlafen|schlaf|sport|hausaufgabe|probe|schulaufgabe|stundenplan|"
                     r"erinner|liste|einkauf|auftrag|nachtschicht|pc\b|computer|rechner|bildschirm|profilbild|status|gedächtnis|weißt du über|merk dir|vergiss|notiz|"
                     r"fokus|sprachtext|sprachbefehle?|projekt(?:eingang|ablage)|gesammelt habe|leg(?:e)? das(?: fürs projekt)? ab|(?:leg|speicher|merk)\w* .{0,30}(?:für|ins?)|schul(?:überblick|übersicht)|neu(?:es)? (?:in der schule|bei edupage|auf edupage)|seit gestern geändert|geburtstag|follow|wartest|beobacht|überwach|not-?aus|protokoll|was hast du heute|lernmodus|lernzeit|stimme\b|gastmodus|modus|durchlass|lass .{0,25}durch|spotify[- ]?(schlüssel|key)|open\.spotify\.com|sprachnachricht|preis-?alarm|vergiss (die |meine )?playlist", re.I)
LOCAL_FAMILY = re.compile(r"\b(licht|lampe|lampen|heller|dunkler|dimm|spiel|musik|song|lied|pause|weiter|lauter|leiser|nächste[rns]? (song|lied)|timer|wecker|"
                          r"wetter|regen|temperatur|wie spät|uhrzeit|welcher tag|datum|s-?bahn|bus\b|zug|abfahrt|verbindung|wie komm|ferien|schultage)\b", re.I)
LOCAL_GUEST = re.compile(r"\b(wetter|regen|wie spät|uhrzeit|welcher tag|datum|s-?bahn|bus\b|zug|abfahrt|verbindung|wie komm|ferien|schultage)\b", re.I)

def guest_mode() -> bool: return bool(state.get("guest_mode", False))

def role_for(ident: dict | None) -> tuple[str, str | None]:
    """-> (rolle, name) unter Beruecksichtigung des Gastmodus."""
    if not ident: return ("boss", None)
    r = ident.get("role") or "gast"
    if r == "boss": return ("boss", None)
    if r == "familie": return ("familie", ident.get("name"))
    return ("gast", None)

def decide(text: str, role: str) -> str:
    """-> 'all' | 'local' (eingebaute Befehle erlaubt) | 'guest_ai' (ChatGPT ohne Werkzeuge) | 'deny'"""
    if role == "boss": return "all"
    t = text.lower()
    if PRIVATE.search(t): return "deny"
    if (LOCAL_FAMILY if role == "familie" else LOCAL_GUEST).search(t): return "local"
    return "guest_ai"

def deny_text(role: str, name: str | None) -> str:
    who = (name or "").capitalize()
    return (f"Sorry {who}, das ist privat. Das mach ich nur für {_owner()}." if who else f"Sorry, das ist privat. Das mach ich nur für {_owner()}.")

def guest_prompt(role: str, name: str | None) -> str:
    o = _owner()
    who = f"{name.capitalize()}, aus der Familie von {o}" if role == "familie" and name else f"einer Person, die du nicht kennst (nicht {o})"
    return (f"Du bist Jarvis, der Assistent von {o}. Gerade sprichst du mit {who}. Sei freundlich, locker und hilfsbereit, duze, antworte kurz (1 bis 4 Sätze, gesprochen, ohne Markdown). "
            f"Du hast in diesem Gespräch KEINEN Zugriff auf die privaten Daten von {o} und gibst nichts über ihn preis: keine Termine, Nachrichten, Mails, Orte, Noten, Pläne, Kontakte oder Gewohnheiten. "
            "Nenne niemanden Chef. Allgemeine Fragen, Wissen, Erklärungen, Witze und Smalltalk sind okay.")
