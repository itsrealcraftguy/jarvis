"""Jarvis-Werkzeuge fuer Claude (lokaler MCP-Server, stdio): Kalender, Schule, Gmail lesen/Entwurf.
Bewusst KEIN Senden und KEIN Loeschen - das laeuft nur ueber Jarvis mit Bestaetigung des Boss."""
import datetime as dt, re, zoneinfo
from mcp.server.fastmcp import FastMCP
TZ = zoneinfo.ZoneInfo("Europe/Berlin")
mcp = FastMCP("jarvis")

def _d(s: str) -> dt.date:
    from jarvis.integrations import schedule
    d = schedule.parse_date(s) if s else None
    if d: return d
    try: return dt.date.fromisoformat(s)
    except Exception: return dt.date.today()

@mcp.tool()
def kalender_termine(von: str, bis: str) -> str:
    """Termine aus allen Google-Kalendern des Boss zwischen zwei Tagen (ISO 2026-11-28 oder 'morgen', 'Freitag', '20.1.27')."""
    from jarvis.integrations import schedule
    a, b = _d(von), _d(bis)
    if b < a: a, b = b, a
    ev = schedule._gcal_events(a, b, skip_holidays=False)
    return "\n".join(f"{d.isoformat()} {t.strftime('%H:%M') if t else 'ganztägig'}: {n}" for d, n, t in ev) or "Keine Termine."

@mcp.tool()
def kalender_eintragen(titel: str, datum: str, uhrzeit: str = "", dauer_minuten: int = 60) -> str:
    """Termin im Google-Kalender anlegen. Nur nutzen, wenn der Boss es ausdruecklich will. Ohne uhrzeit = ganztaegig. uhrzeit z. B. '14:30'."""
    from jarvis.integrations import google
    d = _d(datum)
    if not uhrzeit.strip(): return google.create_allday(titel, d)
    m = re.match(r"(\d{1,2})(?::(\d{2}))?", uhrzeit.strip())
    if not m: return "Uhrzeit nicht verstanden."
    return google.create_event(titel, dt.datetime.combine(d, dt.time(int(m.group(1)), int(m.group(2) or 0)), TZ), minutes=dauer_minuten)

@mcp.tool()
def stundenplan(datum: str) -> str:
    """Stundenplan des Boss (EduPage) fuer einen Tag, inkl. Ausfall/Vertretung."""
    from jarvis.integrations import schedule
    return schedule.timetable_text(_d(datum))

@mcp.tool()
def proben_und_tests() -> str:
    """Anstehende Proben, Schulaufgaben und Tests (EduPage + Kalender)."""
    from jarvis.integrations import schedule
    return schedule.exams_text()

@mcp.tool()
def hausaufgaben() -> str:
    """Offene Hausaufgaben aus EduPage."""
    from jarvis.integrations import schedule
    return schedule.homework_text()

def _mask(t: str) -> str:
    from jarvis.core.brain_graph import mask_codes
    return mask_codes(t)

@mcp.tool()
def gmail_suchen(suche: str = "newer_than:7d", anzahl: int = 10) -> str:
    """Mails des Boss suchen (Gmail-Suchsyntax, z. B. 'from:schule newer_than:30d'). Gibt id, Absender, Betreff, Datum, Vorschau."""
    from jarvis.integrations import google
    u = google.gm().users(); out = []
    for m in u.messages().list(userId="me", q=suche, maxResults=max(1, min(anzahl, 25))).execute().get("messages", []):
        d = u.messages().get(userId="me", id=m["id"], format="metadata", metadataHeaders=["From", "Subject", "Date"]).execute()
        h = {x["name"].lower(): x["value"] for x in d["payload"]["headers"]}
        out.append(f"id={m['id']} | {h.get('date', '')[:22]} | {h.get('from', '')} | {h.get('subject', '')} | {d.get('snippet', '')[:160]}")
    return _mask("\n".join(out)) or "Keine Mails gefunden."

@mcp.tool()
def gmail_lesen(nachricht_id: str) -> str:
    """Eine Mail vollstaendig lesen (Text, max. 6000 Zeichen). Codes werden unkenntlich gemacht."""
    from jarvis.integrations import google
    d = google.gm().users().messages().get(userId="me", id=nachricht_id, format="full").execute()
    return _mask(f"Von: {google._hdr(d, 'From')}\nAn: {google._hdr(d, 'To')}\nBetreff: {google._hdr(d, 'Subject')}\nDatum: {google._hdr(d, 'Date')}\n\n{google._body_text(d)[:6000]}")

@mcp.tool()
def gmail_entwurf(an: str, betreff: str, text: str) -> str:
    """Mail-ENTWURF anlegen (wird NICHT gesendet). Senden macht nur Jarvis nach Bestaetigung des Boss."""
    from jarvis.integrations import google
    google.draft(an, betreff, text); return "Entwurf in Gmail angelegt, nicht gesendet."

@mcp.tool()
def whatsapp_vorschlagen(an: str, text: str) -> str:
    """WhatsApp-Nachricht im Namen des Boss VORSCHLAGEN (an = Name oder Nummer). Sie wird erst gesendet, wenn der Boss mit "Ja" bestaetigt. Gib die zurueckgegebene Frage woertlich an den Boss weiter."""
    import os, httpx
    r = httpx.post("http://127.0.0.1:8080/api/wa/propose", json={"an": an, "text": text}, headers={"Authorization": "Bearer " + os.environ.get("INTERNAL_TOKEN", "")}, timeout=30)
    return r.json().get("reply", "Fehler")

@mcp.tool()
def whatsapp_sprachnachricht_vorschlagen(an: str, text: str) -> str:
    """WhatsApp-SPRACHNACHRICHT im Namen des Boss vorschlagen (Jarvis-Stimme, beginnt immer mit "Hier ist Jarvis ..."). Vorschau geht per Telegram an den Boss, gesendet wird erst nach seinem Ja. Gib die Rueckgabe woertlich weiter."""
    import os, httpx
    r = httpx.post("http://127.0.0.1:8080/api/wa/propose", json={"an": an, "text": text, "voice": True}, headers={"Authorization": "Bearer " + os.environ.get("INTERNAL_TOKEN", "")}, timeout=90)
    return r.json().get("reply", "Fehler")

@mcp.tool()
def jarvis_befehl(befehl: str) -> str:
    """Einen eingebauten Jarvis-Befehl ausfuehren, als kurzer deutscher Satz. Moeglich u. a.: Licht ("mach das Licht im Wohnzimmer an", "Wohnzimmer auf 30 Prozent", "welche Lichter sind an"),
    Timer/Wecker/Erinnerungen ("stell einen Timer auf 10 Minuten", "erinnere mich morgen um 7 an Sport", "weck mich um 6:30", "was läuft für Timer"), Notizen ("notiz: ..."),
    Wetter ("wie wird das Wetter morgen"), Musik auf der Echo ("spiel ..."), Minecraft-Status, Systemstatus, Nachtschicht ("heute Nacht recherchiere ..."), PC ("öffne Firefox am PC").
    Gibt die Antwort von Jarvis zurueck."""
    import os, httpx
    r = httpx.post("http://127.0.0.1:8080/api/local", json={"text": befehl, "pc": " am pc" in befehl.lower()}, headers={"Authorization": "Bearer " + os.environ.get("INTERNAL_TOKEN", "")}, timeout=60)
    return r.json().get("reply", "Fehler")

if __name__ == "__main__": mcp.run()
