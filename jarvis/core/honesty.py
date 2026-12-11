"""Nie "erledigt" ohne Erfolg: Behauptet eine KI-Antwort, Jarvis habe etwas getan (eingetragen, gesendet, geoeffnet,
geschaltet), obwohl in diesem Zug kein passendes Werkzeug lief, wird ein ehrlicher Hinweis angehaengt.
Nur Ich-Aussagen im Perfekt ("Ich habe ... eingetragen"), damit Erzaehlungen/Vergangenes nicht stoeren."""
import re

CLAIMS = [
    (r"(eingetragen|in (?:den|deinen|Ihren) kalender (?:gesetzt|geschrieben)|termin (?:angelegt|erstellt))", ("kalender_eintragen", "jarvis_befehl"), "den Termin eingetragen"),
    (r"(gesendet|geschickt|verschickt|abgeschickt)", ("jarvis_befehl",), "etwas verschickt"),
    (r"(geöffnet|gestartet)", ("pc_oeffnen", "jarvis_befehl"), "etwas geöffnet"),
    (r"(eingeschaltet|ausgeschaltet|angemacht|ausgemacht|eingestellt)", ("jarvis_befehl",), "etwas geschaltet"),
    (r"(gelöscht|entfernt)", ("jarvis_befehl",), "etwas gelöscht"),
]
_ICH = r"\bich hab(?:e)?\b(?![^.!?]{0,40}\b(?:nicht|noch nicht|kein\w*)\b)[^.!?]{0,70}?\b"


def check(out: str, tools: list | None) -> str | None:
    """-> Hinweistext oder None. tools: in diesem Zug aufgerufene Werkzeuge (None = unbekannt -> nichts tun)."""
    if not out or tools is None:
        return None
    low = out.lower(); used = " ".join(str(t).lower() for t in tools)
    for verb, need, what in CLAIMS:
        if re.search(_ICH + verb, low) and not any(n in used for n in need):
            return (f"\n\n(Ehrlich gesagt, Chef: Ich habe in diesem Schritt nicht wirklich {what}. "
                    "Sagen Sie es mir bitte direkt als Befehl, dann mache ich es und prüfe es.)")
    return None
