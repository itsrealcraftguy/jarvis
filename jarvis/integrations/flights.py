"""Flugueberwachung ueber ADS-B (api.adsb.lol, frei, ohne Schluessel; gesendet wird nur das Rufzeichen).
"Verfolge Flug LH 1234" -> alle 3 Min pruefen, melden bei Start (in der Luft) und Landung. "Wo ist Flug LH 1234?" -> jetzt.
Einschraenkung: Manche Airlines fliegen mit abweichendem Rufzeichen (z. B. Lufthansa DLH9MT statt DLH1234);
dann findet man den Flug nur, wenn man das Rufzeichen direkt nennt ("Verfolge Flug DLH9MT")."""
import re, time

import httpx

API = "https://api.adsb.lol/v2/callsign/"
MAP = "https://globe.adsb.lol/?icao="
KEEP_H = 24
AIRLINES = {
    "LH": "DLH", "EW": "EWG", "FR": "RYR", "U2": "EZY", "BA": "BAW", "AF": "AFR", "KL": "KLM", "LX": "SWR", "OS": "AUA",
    "TK": "THY", "EK": "UAE", "QR": "QTR", "DE": "CFG", "X3": "TUI", "4U": "GWI", "VY": "VLG", "IB": "IBE", "AZ": "ITY",
    "SK": "SAS", "AY": "FIN", "LO": "LOT", "UA": "UAL", "DL": "DAL", "AA": "AAL", "SN": "BRU", "EI": "EIN", "W6": "WZZ",
    "PC": "PGT", "HV": "TRA", "TP": "TAP", "A3": "AEE", "LS": "EXS", "BY": "TOM", "DY": "NOZ", "EY": "ETD", "SQ": "SIA",
    "CX": "CPA", "NH": "ANA", "JL": "JAL", "AC": "ACA", "ET": "ETH", "MS": "MSR", "SU": "AFL", "OU": "CTN", "JU": "ASL",
    "XQ": "SXS", "BT": "BTI", "SM": "MSC", "XC": "CAI", "WK": "EDW", "2L": "OAW", "V7": "VOE", "HG": "NLY",
}
_DIR = ["Norden", "Nordosten", "Osten", "Südosten", "Süden", "Südwesten", "Westen", "Nordwesten"]


def callsign(text: str) -> tuple[str, str] | None:
    """'LH 1234' -> ('DLH1234', 'LH 1234'); 'DLH9MT' -> ('DLH9MT', 'DLH9MT')."""
    t = text.strip().lower().replace(" ", "").replace("-", "")
    m = re.fullmatch(r"([a-z]{3})(\d{1,4}[a-z]{0,2})", t) or re.fullmatch(r"([a-z0-9]{2})(\d{1,4}[a-z]{0,2})", t)
    if not m: return None
    code, num = m.group(1).upper(), m.group(2).upper()
    num_plain = num.lstrip("0") or "0"
    if len(code) == 3 and code.isalpha(): return code + num, code + num
    icao = AIRLINES.get(code)
    if not icao: return None
    return icao + num_plain, f"{code} {num}"


def lookup(cs: str, client=None) -> dict | None:
    """Aktueller Zustand oder None (nicht gefunden = am Boden ohne Sender oder Rufzeichen weicht ab)."""
    get = (client or httpx).get
    for attempt in (1, 2):                              # Quelle antwortet manchmal nicht: einmal wiederholen
        try:
            r = get(API + cs, timeout=8, headers={"User-Agent": "jarvis-home-assistant"}); r.raise_for_status(); break
        except Exception:
            if attempt == 2: raise
            time.sleep(1.5)
    ac = [a for a in r.json().get("ac") or [] if (a.get("flight") or "").strip().upper() == cs]
    if not ac: return None
    a = ac[0]
    alt = a.get("alt_baro")
    ground = alt == "ground" or (isinstance(alt, (int, float)) and alt < 200 and (a.get("gs") or 0) < 60)
    return {"hex": a.get("hex"), "air": not ground, "alt_m": round(alt * 0.3048) if isinstance(alt, (int, float)) else 0,
            "kmh": round((a.get("gs") or 0) * 1.852), "track": a.get("track"), "vs": a.get("baro_rate") or 0,
            "type": a.get("t") or "", "lat": a.get("lat"), "lon": a.get("lon"), "seen": time.time()}


def describe(label: str, s: dict | None) -> str:
    if not s: return f"Flug {label} finde ich gerade nicht in der Luft, Chef. Entweder steht er noch/schon am Boden, oder die Airline nutzt ein anderes Rufzeichen."
    if not s["air"]: return f"Flug {label} steht am Boden ({s['type'] or 'Flugzeug'})." + (f" Karte: {MAP}{s['hex']}" if s.get("hex") else "")
    d = _DIR[int(((s["track"] or 0) + 22.5) % 360 // 45)] if s.get("track") is not None else ""
    trend = " im Steigflug" if s["vs"] > 500 else " im Sinkflug" if s["vs"] < -500 else ""
    alt = f"{s['alt_m']:,}".replace(",", ".")
    return (f"Flug {label} ist in der Luft{trend}: {alt} m Höhe, {s['kmh']} km/h" +
            (f", Richtung {d}" if d else "") + (f" ({s['type']})" if s["type"] else "") + f". Karte: {MAP}{s['hex']}")


def _all() -> dict:
    from jarvis.core import state
    return state.get("flights") or {}


def _save(d: dict):
    from jarvis.core import state
    state.put("flights", d)


def watch(text: str) -> str:
    c = callsign(text)
    if not c: return "Die Flugnummer verstehe ich nicht, Chef. Beispiel: „Verfolge Flug LH 1234“ oder direkt mit Rufzeichen „DLH9MT“."
    cs, label = c; d = _all()
    d[cs] = {"label": label, "since": time.time(), "state": None}
    _save(d)
    try: now = lookup(cs)
    except Exception: now = None
    d = _all()
    if cs in d: d[cs]["state"] = "air" if now and now["air"] else ("ground" if now else None); _save(d)
    return f"✈️ Ich verfolge Flug {label} (Rufzeichen {cs}) bis zu 24 Stunden und melde Start und Landung. " + describe(label, now)


def unwatch(text: str) -> str:
    c = callsign(text); d = _all()
    if not c or c[0] not in d: return "Den Flug verfolge ich gar nicht, Chef."
    d.pop(c[0]); _save(d); return f"Flug {c[1]} verfolge ich nicht mehr."


def check(client=None) -> list[str]:
    """Job: Zustandswechsel melden. -> Meldungstexte (Aufrufer verschickt)."""
    d = _all(); out = []; now = time.time()
    for cs, f in list(d.items()):
        if now - f["since"] > KEEP_H * 3600:
            d.pop(cs); out.append(f"✈️ Flug {f['label']}: Überwachung nach 24 Stunden beendet."); continue
        try: s = lookup(cs, client)
        except Exception: continue
        prev = f.get("state")
        if s and s["air"] and prev != "air":
            out.append(f"🛫 {describe(f['label'], s)}"); f["state"] = "air"
        elif prev == "air" and (s is None or not s["air"]):
            low = (f.get("last") or {}).get("alt_m", 99999) < 3000
            if s is not None or low:
                out.append(f"🛬 Flug {f['label']} ist gelandet." + (f" Karte: {MAP}{s['hex']}" if s else ""))
                d.pop(cs); continue
        if s: f["last"] = {"alt_m": s["alt_m"], "t": now}
    _save(d)
    return out


def handle(t: str):
    m = re.search(r"(?:verfolg\w*|überwach\w*|beobacht\w*|track\w*)\s+(?:den\s+|mal\s+)*flug\s+(.+)$", t)
    if m and not re.search(r"\bnicht mehr\b", t): return watch(m.group(1))
    m = re.search(r"flug\s+(.+?)\s+nicht mehr (?:verfolgen|überwachen)", t) or re.search(r"(?:hör|stopp?)\w* (?:auf )?(?:mit )?(?:dem )?flug\s+(.+?)(?: zu verfolgen)?$", t)
    if m: return unwatch(m.group(1))
    m = re.search(r"wo (?:ist|fliegt|befindet sich) (?:gerade |der |mein |jetzt )*flug\s+(.+)$", t)
    if m:
        c = callsign(m.group(1))
        if not c: return "Die Flugnummer verstehe ich nicht, Chef."
        try: return describe(c[1], lookup(c[0]))
        except Exception: return "Die Flugdaten sind gerade nicht erreichbar, Chef."
    if re.search(r"welche flüge (verfolgst|überwachst) du", t):
        d = _all()
        return ("Ich verfolge: " + ", ".join(f"{f['label']} ({'in der Luft' if f.get('state') == 'air' else 'noch nicht gestartet'})" for f in d.values()) + ".") if d else "Ich verfolge gerade keinen Flug, Chef."
    return None
