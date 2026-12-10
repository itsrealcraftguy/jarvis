"""Morgenbriefing 07:00: Wetter, Termine, Schule, wichtige Mails. Max ~45 s gesprochen."""
import datetime as dt, httpx, zoneinfo
from jarvis.core.config import CFG
TZ = zoneinfo.ZoneInfo("Europe/Berlin")
WMO = {0: "klar", 1: "meist klar", 2: "wolkig", 3: "bedeckt", 45: "neblig", 48: "neblig", 51: "leichter Nieselregen", 53: "Nieselregen", 55: "starker Nieselregen", 61: "leichter Regen", 63: "Regen", 65: "starker Regen",
       71: "leichter Schneefall", 73: "Schneefall", 75: "starker Schneefall", 80: "Schauer", 81: "Schauer", 82: "starke Schauer", 95: "Gewitter"}
def weather() -> str:
    o = CFG["ort"]
    r = httpx.get("https://api.open-meteo.com/v1/forecast", params={"latitude": o["lat"], "longitude": o["lon"], "daily": "temperature_2m_max,temperature_2m_min,weathercode,precipitation_probability_max", "timezone": "Europe/Berlin", "forecast_days": 1}, timeout=15).json()["daily"]
    return f"{WMO.get(r['weathercode'][0], 'wechselhaft')}, zwischen {round(r['temperature_2m_min'][0])} und {round(r['temperature_2m_max'][0])} Grad, Regenwahrscheinlichkeit {r['precipitation_probability_max'][0]} Prozent"
def build() -> str:
    from jarvis.integrations import google, edupage
    n = dt.datetime.now(TZ); parts = [f"Guten Morgen Chef. Heute ist {['Montag','Dienstag','Mittwoch','Donnerstag','Freitag','Samstag','Sonntag'][n.weekday()]} der {n.day}. {['Januar','Februar','März','April','Mai','Juni','Juli','August','September','Oktober','November','Dezember'][n.month-1]}."]
    try: parts.append("Wetter: " + weather() + ".")
    except Exception: parts.append("Das Wetter konnte ich nicht abrufen.")
    try:
        ev = google.day_events(n.date()); parts.append("Termine heute: " + google.speak_events(ev) + ".")
    except Exception: parts.append("Den Kalender erreiche ich gerade nicht.")
    try:
        from jarvis.core import state
        if state.get("away_until", "") >= n.date().isoformat(): parts.append("Reisemodus ist an, die Schule lasse ich aus.")
        elif n.weekday() < 5: parts.append("Schule: " + edupage.summary_for(n.date()))
    except Exception: pass
    try:
        mails = google.unread_overview(5)
        parts.append(f"{len(mails)} neue wichtige Mails" + (": " + "; ".join(f"{m['from']}, {m['subject']}" for m in mails[:3]) if mails else ".") if mails else "Keine neuen wichtigen Mails.")
    except Exception: pass
    return " ".join(parts)

_WX = {"t": 0.0, "r": None}
def weather_day(offset: int = 0) -> str:
    """Wetter fuer heute (0) oder morgen (1), lokal ueber Open-Meteo (ohne ChatGPT)."""
    import time
    o = CFG["ort"]
    if _WX["r"] is None or time.time() - _WX["t"] > 600:            # 10 Min Zwischenspeicher (Open-Meteo braucht manchmal ~2 s)
        _WX["r"] = httpx.get("https://api.open-meteo.com/v1/forecast", params={"latitude": o["lat"], "longitude": o["lon"], "daily": "temperature_2m_max,temperature_2m_min,weathercode,precipitation_probability_max,wind_speed_10m_max",
                      "current": "temperature_2m,weathercode", "timezone": "Europe/Berlin", "forecast_days": 3}, timeout=8).json(); _WX["t"] = time.time()
    r = _WX["r"]
    d = r["daily"]; i = offset; tag = ["heute", "morgen", "übermorgen"][offset]
    now = f" Aktuell sind es {round(r['current']['temperature_2m'])} Grad." if offset == 0 else ""
    return (f"{tag.capitalize()} wird es {WMO.get(d['weathercode'][i], 'wechselhaft')}, zwischen {round(d['temperature_2m_min'][i])} und {round(d['temperature_2m_max'][i])} Grad, "
            f"Regenwahrscheinlichkeit {d['precipitation_probability_max'][i]} Prozent, Wind bis {round(d['wind_speed_10m_max'][i])} Kilometer pro Stunde.{now}")
