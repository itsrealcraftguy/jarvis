"""Universal Command Palette: alle Jarvis-Funktionen durchsuchbar (fuer Strg+K in den Oberflaechen, spaeter Uhr/eigenes OS).
Jeder Eintrag ist ein echter Befehl, den Jarvis versteht ("say"), oder eine Seite ("open"). "ask": der Befehl braucht noch
eine Eingabe (wird ins Suchfeld uebernommen statt sofort ausgefuehrt). Kritisches laeuft wie immer ueber die Ja-Rueckfrage."""

C = [
    # Haus
    ("Licht an", "Zuhause", "mach das licht an", False), ("Licht aus", "Zuhause", "mach das licht aus", False),
    ("Licht dimmen …", "Zuhause", "licht auf ", True), ("Raumklima", "Zuhause", "wie warm ist es in meinem zimmer", False),
    # PC
    ("PC sperren", "PC", "sperr den pc", False), ("PC herunterfahren", "PC", "fahr den pc runter", False),
    ("PC neu starten", "PC", "starte den pc neu", False), ("PC einschalten", "PC", "mach meinen pc an", False),
    ("macOS booten", "PC", "boote macos", False), ("Windows 11 booten", "PC", "boote windows", False),
    ("Windows XP booten", "PC", "boote windows xp", False), ("PC-Status", "PC", "pc status", False),
    ("Programm öffnen …", "PC", "öffne ", True), ("Lautstärke …", "PC", "lautstärke auf ", True),
    # Musik
    ("Musik abspielen", "Musik", "spiel meine musik", False), ("Song suchen und abspielen …", "Musik", "spiel ", True),
    ("Passende Musik", "Musik", "spiel was passendes", False), ("Pause", "Musik", "pause", False), ("Nächster Song", "Musik", "nächster song", False),
    ("Was läuft gerade?", "Musik", "was läuft gerade", False),
    # Tag
    ("Was steht heute an?", "Tag", "was steht heute an", False), ("Was steht morgen an?", "Tag", "was steht morgen an", False),
    ("Wetter", "Tag", "wie wird das wetter", False), ("Timer …", "Tag", "timer ", True), ("Wecker …", "Tag", "stell einen wecker auf ", True),
    ("Erinnerung …", "Tag", "erinner mich ", True), ("Termin eintragen …", "Tag", "trag einen termin ein ", True),
    ("Termin löschen …", "Tag", "lösch den termin ", True),
    # Schule
    ("Stundenplan morgen", "Schule", "stundenplan morgen", False), ("Hausaufgaben", "Schule", "welche hausaufgaben habe ich", False),
    ("Proben und Tests", "Schule", "welche proben stehen an", False), ("Meine Noten", "Schule", "meine noten", False),
    ("Ferien-Countdown", "Schule", "wann sind ferien", False),
    # Unterwegs
    ("Wo bin ich?", "Unterwegs", "wo bin ich", False), ("Nächste S-Bahn", "Unterwegs", "wann fährt die nächste s-bahn", False),
    ("Weg zu …", "Unterwegs", "wie komme ich zu ", True), ("Einkaufsliste", "Unterwegs", "was steht auf der einkaufsliste", False),
    ("Auf die Einkaufsliste …", "Unterwegs", "schreib auf die einkaufsliste ", True),
    # Kommunikation
    ("Mails sortieren", "Mails", "sortier meine mails", False), ("Neues in den Mails", "Mails", "was gibt's neues in meinen mails", False),
    ("Newsletter-Übersicht", "Mails", "welche newsletter", False), ("Sortierung rückgängig", "Mails", "sortierung rückgängig", False),
    ("Gesperrte Nummern", "Telefon", "welche nummern sind gesperrt", False), ("Nummer sperren …", "Telefon", "sperr die nummer ", True),
    # Gedaechtnis
    ("Was weißt du über mich?", "Gedächtnis", "was weißt du über mich", False), ("Gedächtnis-Zeitleiste", "Gedächtnis", "gedächtnis zeitleiste", False),
    ("Merk dir …", "Gedächtnis", "merk dir ", True), ("Korrigieren …", "Gedächtnis", "korrigiere ", True), ("Vergessen …", "Gedächtnis", "vergiss das mit ", True),
    # Jarvis
    ("Status", "Jarvis", "status", False), ("Welcher Modus?", "Jarvis", "welcher modus", False),
    ("Auf lokal wechseln", "Jarvis", "wechsel auf lokal", False), ("Auf Cloud wechseln", "Jarvis", "wechsel auf cloud", False),
    ("Was machst du gerade?", "Jarvis", "was machst du gerade", False), ("Auftrag im Hintergrund …", "Jarvis", "auftrag: ", True),
    ("Heute Nacht erledigen …", "Jarvis", "heute nacht: ", True), ("Not-Aus", "Jarvis", "not-aus", False),
    ("Codex-Antwort …", "Coding", "codex: ", True),
    ("Zwischenablage aufs Handy", "PC", "schick mir die zwischenablage", False), ("In PC-Zwischenablage …", "PC", "kopier: ", True),
    ("Neueste Download-Datei schicken", "PC", "schick mir die neueste datei", False),
    ("Downloads aufräumen", "PC", "räum meine downloads auf", False), ("Downloads rückgängig", "PC", "downloads rückgängig", False),
]
PAGES = [("Mission Control", "/mission"), ("Zeitleiste", "/timeline"), ("Präsentation", "/present"), ("Kontrollzentrum", "/control"), ("Gedächtnis", "/memory"), ("Geräte-Radar", "/radar"), ("Gehirn", "/brain"), ("HUD", "/hud"), ("App", "/app")]


def items() -> list[dict]:
    out = [{"title": t, "cat": c, "say": s, "ask": a} for t, c, s, a in C]
    out += [{"title": t, "cat": "Seiten", "open": u} for t, u in PAGES]
    return out
