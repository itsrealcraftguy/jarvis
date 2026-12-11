"""Freigegebene Chats auf offene Plaene pruefen. NUR Chats, die der Chef ausdruecklich freigibt ("Gib den Chat mit Max
fuer Plaene frei"). Pruefung lokal per Regeln (Zeitangabe + Plan-Wort), keine KI, nichts verlaesst den Server.
Es wird nichts eingetragen: Jarvis schlaegt nur vor ("soll ich eintragen?"). Jede Nachricht hoechstens einmal."""
import hashlib, re, time

WEEKDAYS = r"montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|wochenende"
WHEN = re.compile(rf"\b(heute( abend| nachmittag)?|morgen|übermorgen|nächste[nrs]? woche|(am |diesen |nächsten )?({WEEKDAYS})|\d{{1,2}}\.\d{{1,2}}\.?|um \d{{1,2}}([:.]\d{{2}})?( uhr)?|\d{{1,2}}( |:)?uhr)\b", re.I)
PLAN = re.compile(r"\b(treffen|treff|kommst du|komm(e|en|t)? (vorbei|mit|rüber)|lass(t)? uns|wollen wir|sollen wir|gehen wir|machen wir|bin dabei|bist du dabei|"
                  r"zocken|zocke|spielen|kino|essen gehen|feiern|party|training|abholen|hol(e|st)? dich|verabred\w*|termin|ausflug|schwimmen|fußball)\b", re.I)
NOPE = re.compile(r"\b(kann (ich |er |sie |wir )?(leider )?nicht|keine zeit|abgesagt|fällt aus|doch nicht|war gestern|letzte[nrs]? woche)\b", re.I)


def _allowed() -> dict:
    from jarvis.core import state
    return state.get("chatplan_allow") or {}


def allow(name: str) -> str:
    from jarvis.core import state
    name = name.strip(" .!?„“\"").strip()
    if len(name) < 2: return "Welchen Chat soll ich freigeben, Chef?"
    a = _allowed(); a[name.lower()] = {"name": name, "since": time.time()}; state.put("chatplan_allow", a)
    return (f"Freigegeben, Chef: Den Chat „{name}“ prüfe ich zweimal am Tag auf Verabredungen (nur hier auf dem Server, ohne KI). "
            "Ich trage nichts selbst ein, ich frage vorher. Zurücknehmen mit „Chat mit " + name + " nicht mehr prüfen“.")


def disallow(name: str) -> str:
    from jarvis.core import state
    a = _allowed()
    if a.pop(name.strip(" .!?").lower(), None) is None: return "Der Chat war gar nicht freigegeben, Chef."
    state.put("chatplan_allow", a); return f"Erledigt, den Chat „{name.strip()}“ prüfe ich nicht mehr."


def _match(item: dict, allowed: dict) -> str | None:
    who = (item.get("group") or item.get("name") or "").lower()
    for k, v in allowed.items():
        if k == who or (len(k) >= 3 and k in who): return v["name"]
    return None


def is_plan(text: str) -> bool:
    return bool(text) and bool(WHEN.search(text)) and bool(PLAN.search(text)) and not NOPE.search(text)


def scan(items: list[dict]) -> list[dict]:
    """-> neue Plan-Kandidaten aus freigegebenen Chats [{chat, name, text, ts}] (merkt sich, was schon gemeldet wurde)."""
    from jarvis.core import state
    allowed = _allowed()
    if not allowed: return []
    seen = state.get("chatplan_seen") or {}
    now = time.time(); seen = {k: v for k, v in seen.items() if now - v < 7 * 86400}
    out = []
    for it in items:
        chat = _match(it, allowed)
        if not chat or not is_plan(it.get("text") or ""): continue
        key = hashlib.sha1(f"{it.get('chat')}|{it.get('ts')}|{it.get('text')}".encode()).hexdigest()[:16]
        if key in seen: continue
        seen[key] = now
        out.append({"chat": chat, "name": it.get("name") or "?", "text": (it.get("text") or "")[:300], "ts": it.get("ts")})
    state.put("chatplan_seen", seen)
    return out


def notice(found: list[dict]) -> str:
    lines = [f"• {f['chat']}" + (f" ({f['name']})" if f["name"] and f["name"] != f["chat"] else "") + f": „{f['text']}“" for f in found[:6]]
    return ("📅 In freigegebenen Chats klingt das nach Plänen, Chef:\n" + "\n".join(lines) +
            "\nSoll ich etwas eintragen? Sagen Sie z. B. „Trag ein: Samstag 15 Uhr zocken mit Max“.")


def handle(t: str, raw: str):
    m = re.search(r"gib (?:den )?chat (?:mit |von )?(.+?) (?:für|zum prüfen auf) (?:pläne|planung|verabredungen) frei", t)
    if m: return allow(raw[m.start(1):m.end(1)] if len(raw) == len(t) else m.group(1))
    m = re.search(r"chat (?:mit |von )?(.+?) nicht mehr (?:prüfen|überwachen|auf pläne prüfen)", t)
    if m: return disallow(m.group(1))
    if re.search(r"welche chats (?:sind |hast du )?(?:freigegeben|prüfst du)", t):
        a = _allowed()
        return ("Freigegeben für Pläne: " + ", ".join(v["name"] for v in a.values()) + ".") if a else "Kein Chat ist für Pläne freigegeben, Chef."
    return None
