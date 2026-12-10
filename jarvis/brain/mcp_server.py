"""Jarvis-Werkzeuge fuer ChatGPT (lokaler MCP-Server, stdio): Kalender, Schule, Gmail lesen/Entwurf.
Bewusst KEIN Senden und KEIN Loeschen - das laeuft nur ueber Jarvis mit Bestaetigung des Chefs."""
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
    """Termine aus allen Google-Kalendern des Chefs zwischen zwei Tagen (ISO 2026-11-28 oder 'morgen', 'Freitag', '20.1.27')."""
    from jarvis.integrations import schedule
    a, b = _d(von), _d(bis)
    if b < a: a, b = b, a
    ev = schedule._gcal_events(a, b, skip_holidays=False)
    return "\n".join(f"{d.isoformat()} {t.strftime('%H:%M') if t else 'ganztägig'}: {n}" for d, n, t in ev) or "Keine Termine."

@mcp.tool()
def kalender_eintragen(titel: str, datum: str, uhrzeit: str = "", dauer_minuten: int = 60) -> str:
    """Termin im Google-Kalender anlegen. Nur nutzen, wenn der Chef es ausdruecklich will. Ohne uhrzeit = ganztaegig. uhrzeit z. B. '14:30'."""
    from jarvis.integrations import google
    d = _d(datum)
    if not uhrzeit.strip(): return google.create_allday(titel, d)
    m = re.match(r"(\d{1,2})(?::(\d{2}))?", uhrzeit.strip())
    if not m: return "Uhrzeit nicht verstanden."
    return google.create_event(titel, dt.datetime.combine(d, dt.time(int(m.group(1)), int(m.group(2) or 0)), TZ), minutes=dauer_minuten)

@mcp.tool()
def stundenplan(datum: str) -> str:
    """Stundenplan des Chefs (EduPage) fuer einen Tag, inkl. Ausfall/Vertretung."""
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
    """Mails des Chefs suchen (Gmail-Suchsyntax, z. B. 'from:schule newer_than:30d'). Gibt id, Absender, Betreff, Datum, Vorschau."""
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
    """Mail-ENTWURF anlegen (wird NICHT gesendet). Senden macht nur Jarvis nach Bestaetigung des Chefs."""
    from jarvis.integrations import google
    google.draft(an, betreff, text); return "Entwurf in Gmail angelegt, nicht gesendet."

@mcp.tool()
def whatsapp_vorschlagen(an: str, text: str) -> str:
    """WhatsApp-Nachricht im Namen des Chefs VORSCHLAGEN (an = Name oder Nummer). Sie wird erst gesendet, wenn der Chef mit "Ja" bestaetigt. Gib die zurueckgegebene Frage woertlich an den Chef weiter."""
    import os, httpx
    r = httpx.post("http://127.0.0.1:8080/api/wa/propose", json={"an": an, "text": text}, headers={"Authorization": "Bearer " + os.environ.get("INTERNAL_TOKEN", "")}, timeout=30)
    return r.json().get("reply", "Fehler")

@mcp.tool()
def whatsapp_sprachnachricht_vorschlagen(an: str, text: str) -> str:
    """WhatsApp-SPRACHNACHRICHT im Namen des Chefs vorschlagen (Jarvis-Stimme, beginnt immer mit "Hier ist Jarvis ..."). Vorschau geht per Telegram an den Chef, gesendet wird erst nach seinem Ja. Gib die Rueckgabe woertlich weiter."""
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

def _pc(action: str, args: dict | None = None, timeout=60) -> dict:
    import os, httpx
    try: return httpx.post("http://127.0.0.1:8080/api/pc", json={"action": action, "args": args or {}}, headers={"Authorization": "Bearer " + os.environ.get("INTERNAL_TOKEN", "")}, timeout=timeout).json()
    except Exception as e: return {"ok": False, "error": str(e)[:120]}
def _r(res: dict) -> str: return str(res.get("result")) if res.get("ok") else "Fehler: " + str(res.get("error"))

@mcp.tool()
def pc_status() -> str:
    """Zustand des PCs des Chefs (Arch Linux, KDE, RTX 5070): CPU/GPU-Temperatur und Auslastung, RAM, Grafikspeicher, SSD-Gesundheit und -Temperatur, freier Speicher, Internet-Ping, groesste Prozesse."""
    res = _pc("sysinfo", timeout=30)
    if not res.get("ok"): return "Fehler: " + str(res.get("error"))
    from jarvis.integrations import pcmon
    i = res["result"]; bad = pcmon.problems(i)
    return pcmon.summary(i) + (" Probleme: " + "; ".join(m for _, m in bad) if bad else " Keine Probleme.")

from mcp.server.fastmcp import Image as _Img
@mcp.tool()
def pc_bildschirm(monitor: int = 1) -> list:
    """Bildschirmfoto eines Monitors am PC des Chefs (1 = links, 2 = rechts), verkleinert auf 1456 Pixel Breite.
    Alle Koordinaten fuer pc_klicken beziehen sich auf genau dieses Bild (x nach rechts, y nach unten) und denselben Monitor."""
    res = _pc("screen", {"monitor": monitor}, timeout=40)
    if not res.get("ok"): return ["Fehler: " + str(res.get("error"))]
    x = res["result"]; import base64
    return [_Img(data=base64.b64decode(x["b64"]), format="jpeg"), f"Monitor {x['monitor']} von {x['monitors']}, Bild {x['w']}x{x['h']}, Mauszeiger: {x['cursor']}"]

@mcp.tool()
def pc_klicken(x: int, y: int, monitor: int = 1, taste: str = "left", doppelklick: bool = False) -> str:
    """Klickt am PC an Position (x, y) im zuletzt gemachten Bildschirmfoto dieses Monitors. taste: left, right oder middle.
    Mach danach wieder ein pc_bildschirm, um zu pruefen, ob es geklappt hat."""
    return _r(_pc("click", {"x": x, "y": y, "monitor": monitor, "button": taste, "double": doppelklick}))

@mcp.tool()
def pc_tippen(text: str) -> str:
    """Tippt Text ins gerade aktive Feld am PC (ueber die Zwischenablage, Umlaute gehen). Vorher ins Feld klicken."""
    return _r(_pc("type", {"text": text}))

@mcp.tool()
def pc_taste(kombination: str) -> str:
    """Drueckt eine Taste oder Kombination am PC, z. B. "enter", "esc", "tab", "ctrl+l", "ctrl+t", "alt+tab", "ctrl+w", "super", "f5", "pagedown"."""
    return _r(_pc("key", {"combo": kombination}))

@mcp.tool()
def pc_scrollen(menge: int) -> str:
    """Scrollt am PC an der aktuellen Mausposition. Positiv = nach unten, negativ = nach oben (etwa 3 bis 10 pro Bildschirm)."""
    return _r(_pc("scroll", {"amount": menge}))

@mcp.tool()
def pc_oeffnen(app_oder_url: str) -> str:
    """Oeffnet am PC eine App (firefox, dolphin, konsole, spotify, discord, kate, einstellungen) oder eine URL (https://...) im Firefox."""
    s = app_oder_url.strip()
    if s.startswith("http"): return _r(_pc("open_url", {"url": s}))
    return _r(_pc("open_app", {"name": s.lower()}))

@mcp.tool()
def musik_verlauf(tage: int = 30) -> str:
    """Was der Chef in letzter Zeit gehoert hat (Spotify am PC): Top-Kuenstler, Top-Songs, Uhrzeiten, zuletzt gehoert.
    Nutze das IMMER bei Fragen zu seinem Musikgeschmack, Lieblingskuenstlern oder Musikempfehlungen, statt nur den aktuellen Song zu nehmen."""
    from jarvis.integrations import musiclog
    return musiclog.summary(int(tage))

@mcp.tool()
def musik_jetzt() -> str:
    """Welcher Song gerade am PC laeuft (Spotify)."""
    res = _pc("spotify", {"cmd": "status"}, timeout=15)
    x = res.get("result") or {}
    if not res.get("ok") or not x.get("running"): return "Spotify laeuft am PC gerade nicht (oder der PC ist aus)."
    return f"{x.get('title', '')} von {x.get('artist', '')} ({'spielt' if x.get('status') == 'Playing' else 'pausiert'})"

if __name__ == "__main__":
    from jarvis.core import config  # Lädt die Dienstumgebung für die lokalen Werkzeuge.

    mcp.run()
