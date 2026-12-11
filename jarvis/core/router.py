"""Lokale Intents zuerst (ohne ChatGPT). Gibt Antworttext oder None zurueck."""
import re, time, datetime as dt, zoneinfo
from jarvis.core import state
TZ = zoneinfo.ZoneInfo("Europe/Berlin")
WD = ["Montag","Dienstag","Mittwoch","Donnerstag","Freitag","Samstag","Sonntag"]
MON = ["Januar","Februar","März","April","Mai","Juni","Juli","August","September","Oktober","November","Dezember"]
def _spoken_time(n):
    return f"{n.hour} Uhr" + (f" {n.minute}" if n.minute else "")
def speakable(r: str, n: int = 300) -> str:
    """Wissens-/Notiz-Treffer sprechbar machen: ohne [Pfad], #, Aufzaehlungszeichen; am Satzende kuerzen."""
    if not r: return ""
    r = re.sub(r"\[[^\]]*\.md\]", " ", r); r = re.sub(r"(^|\s)#+\s*", " ", r); r = re.sub(r"[*_`>]|^\s*-\s+", "", r, flags=re.M)
    r = re.sub(r"\(\d{4}-\d{2}-\d{2}\)", "", r); r = re.sub(r"\s+", " ", r).strip(); r = re.sub(r"\s+([.!?])", r"\1", r)
    if len(r) > n:
        cut = r[:n]; i = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? ")); r = cut[:i + 1] if i > 60 else cut.rsplit(" ", 1)[0] + " …"
    return r if r[-1:] in ".!?…" else r + "."

def schedule_ev(text):
    from jarvis.integrations import schedule
    return schedule.parse_new_event(text)

# ---- Tippfehler-Korrektur + "nur antworten, wenn sicher" ----
VOCAB = ["morgen", "übermorgen", "heute", "termin", "termine", "kalender", "stundenplan", "hausaufgaben", "hausaufgabe", "unterricht", "vertretung", "montag", "dienstag",
         "mittwoch", "donnerstag", "freitag", "samstag", "sonntag", "wochenende", "nächste", "woche", "licht", "lampe", "wohnzimmer", "schlafzimmer", "badezimmer", "minecraft",
         "erinnerung", "erinnere", "wecker", "timer", "notiz", "notizen", "briefing", "wetter", "geburtstag", "proben", "schulaufgabe", "eintragen"]
KEEP = {"nicht", "nichts", "dicht", "recht", "leicht", "sicht", "pflicht", "gedicht", "wochen", "woche", "heute", "mögen", "morgen", "bogen", "wagen", "fragen", "tragen", "sagen", "notiz", "rotes", "zimmer", "immer", "nimmer", "timer", "meter", "weiter", "wetter", "retten", "probe", "proben", "lampe", "wecken", "decken", "schrank", "kalt", "jetzt", "sorgen", "borgen", "worden", "morgens", "gestern", "letzte", "letzten", "nächsten", "wetten", "lichter", "termins", "dienst", "tagen", "monat", "kalenders", "lampen", "noten"}
def fix_typos(text: str) -> str:
    """'was steht moprgen im kalnder an' -> 'was steht morgen im kalender an' (nur bekannte Fachwoerter, max. 1-2 Tippfehler)."""
    from rapidfuzz.distance import DamerauLevenshtein
    out = []
    for w in re.findall(r"\w+|\W+", text):
        lw = w.lower()
        if len(lw) >= 5 and lw.isalpha() and lw not in VOCAB and lw not in KEEP:
            best = min(VOCAB, key=lambda v: DamerauLevenshtein.distance(lw, v))
            dmax = 1 if len(best) <= 7 else 2
            if DamerauLevenshtein.distance(lw, best) <= dmax and abs(len(best) - len(lw)) <= dmax: w = best
        out.append(w)
    return "".join(out)
DAYWORD = re.compile(r"\b(heute|morgen|übermorgen|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|wochenende|diese woche|nächste woche|\d{1,2}\.\s?\d{1,2}\.?|\d{1,2}\.?\s*(januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember))\b")
def explicit_day(t: str) -> bool: return bool(DAYWORD.search(t))

def _ev_when(e: dict) -> str:
    try:
        d = dt.datetime.fromisoformat(e["start"]); wd = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][d.weekday()]
        return f"{wd}, {d.day}.{d.month}." + ("" if e.get("allday") else f" um {d.hour}:{d.minute:02d} Uhr")
    except Exception: return e.get("start", "")[:10]

FAST_MUSIC = re.compile(
    r"(?:(?:hey )?jarvis[, ]+)?(?:spiel(?:e| a)?|spill(?: a)?|spil) "
    r"(?:(?:mal|bitte|wieder) )?(?:(?:meine|die) )?(?:musik|mukke)"
    r"(?: (?:an|weiter|ab|bitte))?"
)

def route(text: str, device: str = 'pc'):
    raw = text.strip()
    stripped = raw.lower().strip(" .!?")
    from jarvis.core import focus
    if match := re.fullmatch(r"(?:sprachtext|sprachbefehle?) (?:prüfen|kontrollieren) (an|ein|aus)", stripped):
        enabled = match[1] != "aus"
        return ("pc", "speech_review", {"on": enabled},
                "Sprachtext-Prüfung am PC " + ("an." if enabled else "aus."))
    if cmd := focus.parse(stripped):
        return ("focus", *cmd)
    if re.search(r"(gehirn|hirn) (per|mit der|mit) hand\s*(an|ein|starten)?$|(steuer|dreh)\w* (das )?gehirn (per|mit der) hand", stripped):
        return ("pc", "gestures", {"on": True, "mode": "brain"}, "Gehirn per Hand ist an, Chef: offene Hand bewegen dreht, Daumen und Zeigefinger zusammen und hoch/runter zoomt, Faust eine Sekunde setzt zurück. Öffnen Sie dazu /brain. Aus mit „Gehirn per Hand aus“.")
    if re.search(r"(gehirn|hirn) (per|mit der|mit) hand\s+aus", stripped): return ("pc", "gestures", {"on": False}, "Gehirn per Hand ist aus, die Kamera ist zu.")
    _ag = __import__("jarvis.agents.team", fromlist=["x"]).handle(stripped, raw)        # Multi-Agenten
    if _ag: return _ag
    from jarvis.integrations import project_inbox, school_changes
    if project := project_inbox.parse(raw):
        return ("project_inbox", *project)
    if school_changes.matches(stripped):
        return ("school_changes",)
    if device != "echo" and FAST_MUSIC.fullmatch(stripped):
        return ("music", "play", {}, "")
    if device in ("pc", "app") and re.fullmatch(r"(?:spiel a|spill(?: a)?|spil) (?:meine|die) (?:musi|mussik|muk)", stripped):
        return "Meinen Sie „Spiel meine Musik“? Sagen Sie den Befehl bitte noch einmal."
    text = fix_typos(text)
    t = text.lower().strip(" .!?")
    n = dt.datetime.now(TZ)
    m = re.match(r"(?:korrigier\w*|änder(?!ung)\w*|aktualisier\w*|berichtig\w*)\s+(?:die\s+|den\s+)?(?:erinnerung|eintrag|notiz)?\s*(?:über\s+|zu\s+|an\s+)?(.+?)\s*(?::|\bzu\b|\bauf\b)\s+(.+)$", t)
    if m and not re.search(r"\b(termin|wecker|timer|lautstärke|licht|helligkeit|playlist)\b", t):
        from jarvis.brain import knowledge
        return knowledge.update_fact(m.group(1), raw.split(":", 1)[1].strip() if ":" in raw else m.group(2))
    if re.search(r"(gedächtnis|erinnerungs?)[- ]?(zeitleiste|verlauf|chronik)|was hast du dir (zuletzt|in letzter zeit|neulich|diese woche) gemerkt", t):
        from jarvis.brain import knowledge
        return knowledge.timeline_text(30, spoken=device in ("pc", "echo", "phone"))
    if re.search(r"\b(wie spät|uhrzeit|wieviel uhr|wie viel uhr)\b", t):
        return f"Es ist {_spoken_time(n)}, Chef."
    if re.search(r"\b(welcher tag|welches datum|den wievielten|welcher wochentag)\b", t):
        return f"Heute ist {WD[n.weekday()]}, der {n.day}. {MON[n.month-1]}."
    if re.search(r"\b(wie (warm|kalt)|temperatur|wie viel grad|luftfeuchte|luftfeuchtigkeit|wie feucht)\b", t) and (re.search(r"\b(zimmer|küche|bad|badezimmer|wc|klo|flur|wohnung|drinnen|haus|wohnzimmer|schlafzimmer)\b|\bbei [a-zäöü]+\b", t) or re.search(r"feucht", t)) and not re.search(r"\b(draußen|wetter|morgen|übermorgen)\b", t):
        from jarvis.integrations import climate; return climate.describe(t)
    if re.search(r"hör nicht zu|hoer nicht zu|sei still|stumm", t):
        state.put("mute_until", -1); return "Verstanden, Chef. Ich höre nicht mehr zu."
    if re.fullmatch(r"(das war ich|ich war das|das bin ich|das war ich selbst|war ich|ich|das war doch ich)( (selber|selbst|boss|jarvis))?", t):
        from jarvis.voice import voiceid as _vi
        return ("Alles klar, dann war das Ihre Stimme. Ich habe sie Ihrem Profil hinzugefügt, damit ich Sie nächstes Mal erkenne."
                if _vi.enroll_last_unknown_as_boss() else "Alles klar, kein Problem. Das war wohl nur ein zu kurzer Satz, den ich nicht sicher zuordnen konnte. Ab jetzt melde ich mich bei so kurzen Sätzen nicht mehr.")
    m = re.search(r"(?:das|die stimme)\s+(?:war|ist|eben war)\s+(?:meine?|mein)\s+(schwester|bruder|mama|mutter|papa|vater|oma|opa|cousine?|freundin|freund|kumpel|tante|onkel)\s*,?\s*([a-zäöüß]+)?", t)
    if m:
        from jarvis.voice import voiceid as _vi
        name = (m.group(2) or m.group(1)).strip(); role = "familie" if m.group(1) not in ("freundin", "freund", "kumpel") else "gast_bekannt"
        if _vi.enroll_last_unknown(name, "familie" if role == "familie" else "gast"):
            return f"Alles klar, ich merk mir die Stimme von {name.capitalize()}. {'Sie' if m.group(1) in ('schwester','mama','mutter','oma','cousine','freundin','tante') else 'Er'} darf ab jetzt Allgemeines fragen{', Licht und Musik steuern' if role == 'familie' else ''}, aber nichts Privates von Ihnen."
        return "Ich hab in der letzten Stunde keine fremde Stimme gehört, Chef. Sag's mir direkt nachdem jemand Fremdes mit mir geredet hat."
    if re.search(r"gast-?modus\s*(an|ein|aktivier)|besuch ist da|freunde sind da", t): __import__("jarvis.core.state", fromlist=["x"]).put("guest_mode", True); return "Gastmodus an, Chef. Ich sage am PC nichts Privates mehr laut und antworte nur Ihnen mit privaten Sachen. Sagen Sie „Gastmodus aus“, wenn alle weg sind."
    if re.search(r"gast-?modus\s*(aus|beenden|deaktivier)|besuch ist weg", t): __import__("jarvis.core.state", fromlist=["x"]).put("guest_mode", False); return "Gastmodus aus. Alles wieder normal."
    if re.search(r"(lern|merk dir|trainier)\w*\s+(jetzt\s+)?(meine stimme|mich)\b|stimme (neu )?(lernen|anlernen)", t):
        from jarvis.voice import voiceid as _vi
        _vi.start_learning()
        return f"Gut, ich lerne jetzt Ihre Stimme. Sprechen Sie mir {_vi.BOSS_MIN} Sätze nach. Der erste: „{_vi.SENTENCES[0]}“"
    if re.search(r"(welche|wessen) stimmen? (kennst|erkennst) du|wen erkennst du|stimm(en)?erkennung status|wie gut kennst du meine stimme", t):
        from jarvis.voice import voiceid as _vi
        P = _vi.people(); b = (P.get("boss") or {}).get("samples", 0)
        others = [f"{n.capitalize()} ({p['role']})" for n, p in P.items() if n != "boss"]
        return (f"Ihre Stimme kenne ich aus {b} Sätzen" + (" und lerne noch" if b < _vi.BOSS_MIN else "") + ". " +
                ("Außerdem kenne ich: " + ", ".join(others) + "." if others else "Andere Stimmen kenne ich noch nicht."))
    m = re.search(r"vergiss die stimme (?:von )?([a-zäöüß]+)", t)
    if m:
        from jarvis.voice import voiceid as _vi
        return f"Die Stimme von {m.group(1).capitalize()} ist vergessen." if _vi.forget(m.group(1)) else "Die Stimme kenne ich gar nicht."
    if re.search(r"(wie schnell (denkst|antwortest|bist) du|tokens? pro sekunde|antwortzeit|wie lange brauchst du (zum|für) (denken|antworten))", t):
        return __import__("jarvis.brain.metrics", fromlist=["x"]).text()
    if re.search(r"(wer hat (gerade )?(zugriff|zugang)|welche (geräte|zugänge) haben (zugriff|zugang)|zugangs?[- ]?übersicht|zugriffs?[- ]?übersicht|berechtigungen (anzeigen|zeigen))", t):
        try:
            from jarvis.core.app import CLIENTS as _C
        except Exception: _C = {}
        return __import__("jarvis.core.accessmap", fromlist=["x"]).text(dict(_C))
    _cp = __import__("jarvis.integrations.chatplans", fromlist=["x"]).handle(t, raw)
    if _cp: return _cp
    _fl = __import__("jarvis.integrations.flights", fromlist=["x"]).handle(t)
    if _fl: return _fl
    _vm = __import__("jarvis.phone.voicemail", fromlist=["x"]).handle(t)
    if _vm: return _vm
    mb = re.search(r"\b(ent)?(?:ge)?(?:sperr|block|blockier)\w*\b", t)
    if mb and re.search(r"(nummer|anruf|anrufer|\bihn\b|\bsie\b|\d{6,}|\bdie\b.*\bab\b)", t) and not re.search(r"(handy|bildschirm|pc|tür|haustür)", t):
        import time as _t
        _s = __import__("jarvis.core.state", fromlist=["x"])
        bl = _s.get("call_block", {}) or {}
        if re.search(r"(welche|liste|zeig|alle)", t) and not re.search(r"\d{6,}", t):
            return "Gesperrte Nummern: " + ", ".join(v.get("num", k) for k, v in bl.items()) + "." if bl else "Ich habe gerade keine Nummer gesperrt, Chef."
        nm = re.search(r"(\+?\d[\d /-]{5,}\d)", raw)
        num = re.sub(r"\D", "", nm.group(1)) if nm else ""
        if not num:
            last = _s.get("guard_last") or {}
            if not last or _t.time() - last.get("t", 0) > 7 * 86400: return "Welche Nummer soll ich sperren, Chef? Schreib sie einfach dazu."
            num = re.sub(r"\D", "", last["num"])
        if len(num) < 6: return "Die Nummer ist zu kurz, Chef."
        if mb.group(1):
            if bl.pop(num[-9:], None) is None: return f"{num} war gar nicht gesperrt, Chef."
            _s.put("call_block", bl); return f"{num} ist wieder entsperrt. Ruft sie an, meldet sich wieder der Call Guard."
        bl[num[-9:]] = {"num": num, "t": _t.time()}; _s.put("call_block", bl)
        p = _s.get("guard_pass", {}) or {}
        if p.pop(num[-9:], None) is not None: _s.put("guard_pass", p)
        return f"Erledigt, {num} ist gesperrt. Ich nehme bei ihr nicht mehr ab und melde mich dazu auch nicht mehr. Wieder freigeben geht mit „entsperr {num}“. Wichtig: Das gilt nur für die Jarvis-Nummer, nicht für Ihr Handy."
    m = re.search(r"lass\s+(?:die nummer\s+|den anrufer\s+|die person\s+|ihn\s+|sie\s+|die\s+|den\s+)?(\+?\d[\d /-]{5,}\d)?\s*(?:nochmal\s+|einmal\s+|1x\s+|ein mal\s+)?durch", t)
    if m and re.search(r"\bdurch\b", t):
        import time as _t
        _s = __import__("jarvis.core.state", fromlist=["x"])
        num = re.sub(r"\D", "", m.group(1) or "")
        if not num:
            last = _s.get("guard_last") or {}
            if not last or _t.time() - last.get("t", 0) > 48 * 3600: return "Welche Nummer denn, Chef? In den letzten zwei Tagen hat mich niemand Fremdes angerufen. Sagen Sie „lass“, dann die Nummer, dann „einmal durch“."
            num = re.sub(r"\D", "", last["num"])
        if len(num) < 6: return "Die Nummer ist zu kurz, Chef."
        p = _s.get("guard_pass", {}) or {}; p[num[-9:]] = _t.time() + 24 * 3600; _s.put("guard_pass", p)
        return f"Alles klar. Wenn {num} in den nächsten 24 Stunden nochmal anruft, nehme ich ab und beantworte genau eine Frage, nichts Privates. Danach lege ich auf und sage Ihnen, was gefragt wurde."
    from jarvis.integrations import playlists as _pl
    if _pl.LINK.search(raw) and device != "echo":                        # Spotify-Link geschickt -> Playlist merken
        mn = re.search(r"(?:heißt|namens|name|als)\s*[:„\"]?\s*([^\n„\"“]+?)[“\"]?\s*(?:https?://|$)", raw, re.I)
        n = _pl.remember(raw, mn.group(1).strip() if mn else None)
        if n: return f"Gemerkt: Playlist „{n}“. Sagen Sie einfach „spiel meine Playlist {n}“."
    if re.search(r"(welche|meine) playlists?\b.{0,15}(kennst|hast|gibt)|(liste|zeig).{0,10}meine playlists", t): return _pl.listing()
    mv = re.search(r"vergiss (?:die |meine )?playlist (.+)", t)
    if mv: return _pl.forget(mv.group(1))
    mp = re.match(r"(?:spiel|spiele|mach|leg|starte?)\w*\s+(?:mir\s+)?(?:mal\s+)?(?:(?:meine|die|unsere)\s+)?(?:playlist|liste)\s+(.+?)(?:\s+(?:an|ab|auf))?$", t) \
        or re.match(r"(?:spiel|spiele|mach|leg|starte?)\w*\s+(?:mir\s+)?(?:mal\s+)?meine\s+(.+?)\s+playlist(?:\s+(?:an|ab))?$", t)
    if mp and device != "echo":
        hit = _pl.match(mp.group(1))
        if hit: return ("music", "play", {"query": hit[0], "uri": hit[1]}, "")
        if re.search(r"\bmeine\b", t): return f"Die Playlist „{mp.group(1)}“ kenne ich noch nicht, Chef. Schick mir in Spotify Teilen → Link kopieren, dann merk ich sie mir. " + (_pl.listing() if _pl._all() else "")
    mclip = re.match(r"(?:kopier\w*|in die zwischenablage|zwischenablage)\s*(?:am pc\s*)?:\s*(.+)$", raw, re.I | re.S)
    if mclip: return ("clip", "set", mclip.group(1).strip())
    if re.search(r"(schick|send|gib|zeig)\w*\s+(mir\s+)?(die\s+|meine\s+)?zwischenablage|was (ist|steht) in (meiner|der) zwischenablage|zwischenablage (aufs|ans|zum) handy", t): return ("clip", "get")
    if re.search(r"schick\w*\s+(mir\s+)?(die\s+)?(neueste|letzte)\s+(datei|download)", t): return ("pcfile", "latest")
    if re.search(r"downloads?(?:-?ordner)?\s+(rückgängig|zurück)", t): return ("downloads", "undo")
    if re.search(r"(räum\w*|sortier\w*|ordne?\w*)\s+(\w+\s+){0,2}?downloads?(?:-?ordner)?(\s+auf)?\b|downloads?(?:-?ordner)?\s+(aufräumen|sortieren|ordnen)", t): return ("downloads", "plan")
    from jarvis.integrations import pcpower as _pp
    _ask = __import__("jarvis.core.state", fromlist=["x"]).get("pc_wake_ask") or 0
    if _ask and time.time() - float(_ask) < 300 and _pp.answer_os(t) and len(t.split()) <= 6:
        return ("pcpower", "wake_os", _pp.answer_os(t))
    _pw = _pp.parse(t)
    if _pw == "wake": return ("pcpower", "wake", _pp.os_of(t))
    if _pw == "switch": return ("pcpower", "switch", _pp.os_of(t))
    if _pw: return ("pcpower", _pw)
    mcx = re.match(r"codex\s*(?:nr\.?\s*)?(\d{1,3})?\s*[:,]?\s+(.+)$", raw, re.I | re.S) or re.match(r"codex\s*(?:nr\.?\s*)?(\d{1,3})\s+([a-f])$", raw, re.I)
    if mcx:
        from jarvis.integrations import coding as _cd
        if _cd.open_questions():
            return ("codexanswer", int(mcx.group(1)) if mcx.group(1) else None, mcx.group(2).strip())
    if re.search(r"\bweb[- ]?sitzung(en)?\s+(beenden|schlie\w+|abmelden|sperren|rauswerfen)", t): return ("webaccess", "revoke")
    if re.fullmatch(r"(gib mir |schick mir )?(einen |den )?(web[- ]?zugang|web[- ]?code|webzugang)( bitte)?", t): return ("webaccess", "code")
    mg = re.search(r"google[- ]?(?:stimme|tts|sprache|voice)[- ]?(?:schlüssel|key|api[- ]?key)\s*:?\s*(AIza[\w-]{20,})", raw, re.I)
    if mg: return ("gctts_key", mg.group(1))
    mo = re.search(r"omniroute[- ]?(?:schlüssel|key|api[- ]?key)\s*:?\s*(\S{16,})", raw, re.I)
    if mo:
        from jarvis.brain import omniroute as _om
        return ("✅ OmniRoute ist verbunden, Chef. Fällt ChatGPT aus, weiche ich ab jetzt über Ihre OmniRoute-Anbieter aus. Die Nachricht mit dem Schlüssel können Sie jetzt löschen."
                if _om.save_key(mo.group(1)) else "Den Schlüssel nimmt OmniRoute nicht an, Chef. Bitte im Dashboard unter API Keys einen neuen anlegen.")
    if re.search(r"\b(wechsel\w*|schalt\w*|geh\w*|umschalt\w*)\b.{0,12}\b(auf|in den|zu)\b.{0,6}\b(lokal\w*|local|offline)\b", t) or re.fullmatch(r"(lokaler modus|local mode|lokal modus)( an| ein)?", t):
        return ("coreswitch", "local")
    if re.search(r"\b(wechsel\w*|schalt\w*|geh\w*|umschalt\w*)\b.{0,12}\b(auf|in den|zu|zurück)\b.{0,6}\b(cloud|online|chatgpt)\b", t) or re.fullmatch(r"(cloud modus|cloud mode)( an| ein)?", t):
        return ("coreswitch", "cloud")
    if re.fullmatch(r"(welcher|in welchem) (modus|kern)( bist du| läuft)?( gerade)?|bist du (lokal|in der cloud)", t):
        from jarvis.brain import omniroute as _om, codex_bridge as _cb
        if _om.brain_mode() == "local": return "Lokaler Modus, Chef. Keine Cloud-KI, nur Grafikkarte und Server."
        lt = _cb.limit_text()
        return "Cloud-Modus, Chef. " + (f"ChatGPT ist gerade gesperrt ({lt})" + (", ich weiche über OmniRoute aus." if _om.usable() else ", ich denke deshalb lokal.") if lt else "ChatGPT antwortet normal.")
    m = re.search(r"spotify[- ]?(schlüssel|key|zugang\w*)\s*:?\s*([a-f0-9]{32})\s+([a-f0-9]{32})", raw, re.I)
    if m:
        from jarvis.integrations import spotapi as _sa
        return ("✅ Spotify-Suche eingerichtet, Chef. Ab jetzt finde ich Songs auch ohne ChatGPT, und schneller. Sie können Ihre Nachricht mit den Schlüsseln jetzt löschen."
                if _sa.save_keys(m.group(2), m.group(3)) else "Die Spotify-Schlüssel funktionieren nicht, Chef. Prüfen Sie Client-ID und Secret in Ihrer Spotify-App.")
    from jarvis.integrations import transit as _tr
    _c = _tr.parse(t)
    if _c: return ("transit",) + _c
    mvn = re.search(r"(?:was\s+(?:hat|sagt|meint|wollte|will)\s+([a-zäöüß]+)\s+(?:\w+\s+){0,4}?sprachnachricht)|sprachnachricht\s+von\s+([a-zäöüß]+)|(?:fass|hör|hoer|spiel|lies)\w*\s+(?:mir\s+)?(?:die\s+)?(?:letzte\s+)?sprachnachricht(?:\s+von\s+([a-zäöüß]+))?", t)
    if mvn and "sprachnachricht" in t and not re.search(r"(schick|schreib|sende|nimm\w* .{0,10}auf)", t):
        return ("vnote", next((g for g in mvn.groups() if g and g not in ("die", "der", "mir", "seiner", "ihrer", "in")), ""))
    mds = re.search(r"(?:schick|send|verschick)\w*\s+(?:mir\s+)?(?:den|die|das|meinen|meine)?\s*(?:(.{1,40}?)[- ]?)?(?:entwurf|e-?mail|mail)\s*(.{0,40}?)\s*(?:jetzt\s+)?(?:ab|los|raus|weg)?$", t)
    if mds and re.search(r"(entwurf|mail)", t) and not re.search(r"\b(an|schreib\w*|antwort\w*)\b\s+\w+\s*:", t):
        q = re.sub(r"^(an|von)\s+", "", " ".join(x for x in (mds.group(1), mds.group(2)) if x).strip())
        return ("draftsend", q)
    from jarvis.integrations import pricewatch as _pw
    _c = _pw.parse(t)
    if _c: return _pw.add(_c[1], _c[2]) if _c[0] == "add" else _pw.listing() if _c[0] == "list" else _pw.delete(_c[1])
    from jarvis.integrations import translate as _trl
    _c = _trl.parse(t)
    if _c: return ("translate",) + _c
    if re.fullmatch(r"(jarvis[, ]*)?(gute nacht|nacht|ich geh(e)? (jetzt )?(schlafen|pennen|ins bett)|ich bin (jetzt )?im bett)( jarvis)?", t): return ("routine", "nacht")
    if re.fullmatch(r"(jarvis[, ]*)?guten morgen( jarvis)?", t): return ("routine", "morgen")
    if re.fullmatch(r"(jarvis[, ]*)?(ich geh(e)? (jetzt )?(los|raus|weg)|ich bin (dann )?weg|ich mach mich (jetzt )?(los|auf den weg))( jarvis)?", t): return ("routine", "los")
    if re.search(r"abend-?vorschau|vorschau (für|auf) morgen|was erwartet mich morgen", t): return ("routine", "vorschau")
    from jarvis.integrations import student as _stu
    _c = _stu.grades_parse(t)
    if _c: return _stu.grades(_c)
    _c = _stu.learn_parse(t)
    if _c: return ("learn",) + _c
    if re.search(r"ferien\b|schultage (noch|bis)|wie (lange|viele tage) noch bis (weihnachten|ostern|pfingsten|sommer)", t) and not re.search(r"(erinner|trag|kalender ein)", t):
        return ("holidays",)
    from jarvis.integrations import life as _life
    _c = _life.followup_parse(t)
    if _c: return _life.followup(_c)
    _c = _life.money_parse(t)
    if _c: return _life.money(_c)
    _c = _life.health_parse(t)
    if _c: return _life.health(_c)
    if re.search(r"(sortierung|mail-?sortierung)\s+(rückgängig|zurück)|mach\w* die (mail-?)?sortierung rückgängig", t):
        return ("mailcenter", "undo")
    if re.search(r"(sortier\w*|ordne?\w*|aufräum\w*)\s+(mir\s+)?(meine\s+|die\s+|mein\s+|das\s+)?((e-?)?mails|postfach|posteingang)|((e-?)?mails|postfach|posteingang)\s+(sortier|aufräum)|räum\w*\s+(mir\s+)?(mein\w*\s+|das\s+|die\s+)?((e-?)?mails|postfach|posteingang)\s+auf", t):
        return ("mailcenter", "plan")
    if re.search(r"welche newsletter|newsletter (übersicht|abmelden)|von welchen newslettern", t):
        return ("mailcenter", "newsletter")
    if re.search(r"was (ist|gibt'?s) (neues )?in meinen (e-?)?mails|mail-?überblick", t):
        return ("mailsort",)
    if re.search(r"(wie geht'?s|status|zustand|werte)\s+(von\s+)?(meinem|meines|dem|des|vom)\s+(pc|rechner|computer)s?|\b(pc|rechner)[- ]?(status|zustand|werte|check)|(wie (warm|heiß|heiss)|temperatur|auslastung).{0,30}\b(grafikkarte|gpu|cpu|prozessor|pc|rechner|ssd|festplatte)|\b(ssd|festplatte)\b.{0,25}(gesund|zustand|abgenutzt|kaputt|ok)|wie (gut|schnell) ist (mein |das )?(internet|wlan)|\bping\b|wie voll ist (meine |die )?(festplatte|ssd)", t):
        return ("pcstat",)
    if re.search(r"(spiel|mach|leg)\w*\s+(mir\s+)?(mal\s+)?(was|etwas|irgendwas)\s+(passendes|gutes|zur situation|zur stimmung)|passende musik|musik (für|zur|nach) (die |der |meiner )?(situation|stimmung|lage)|(such|wähl)\w* (du )?(mir )?(die )?musik aus", t):
        return ("music_auto",)
    m = re.match(r"(?:spiel|spiele|mach|leg)\w*\s+(?:mir\s+)?(.+?)(?:\s+(?:an|ab|auf))?$", t)
    if m and re.match(r"(spiel|spiele)", t):
        if device == "echo": return ("echo", "play", {"query": m.group(1)}, "")
        q = re.sub(r"\s+(auf|bei|über|mit|in)\s+(spotify|dem pc|meinem pc|pc)$|\s+am pc$", "", m.group(1)).strip()
        if re.fullmatch(r"((meine|die|mal|bitte|jetzt|wieder|einfach|doch)\s+)*(musik|mukke|song|lied|playlist|sachen)?\s*(weiter|wieder|ab|an|fort)?(\s+bitte)?", q):
            return ("music", "play", {}, "")          # "spiel (meine Musik) weiter" = fortsetzen, nicht suchen
        if not re.match(r"^(mit mir|was mit mir|ein spiel|minecraft)\b", q): return ("music", "play", {"query": q}, "")
    mnb = re.fullmatch(r"(?:noch\s+)?(?:ein\s+)?(?:bisschen|bissl|bissel|stück|stückchen|etwas|mal|klein wenig)(?:\s+(?:mehr|noch))?(?:\s+(lauter|leiser))?(?:\s+bitte)?|noch\s+(lauter|leiser)(?:\s+bitte)?", t)
    if mnb and device != "echo":                      # "noch ein bisschen" direkt nach lauter/leiser -> nochmal in dieselbe Richtung
        import time as _t
        lv = __import__("jarvis.core.state", fromlist=["x"]).get("last_vol") or {}
        word = mnb.group(1) or mnb.group(2) if mnb.lastindex else None
        if word or (lv and _t.time() - lv.get("t", 0) < 180):
            d = (0.08 if word == "lauter" else -0.08) if word else (0.08 if lv.get("d", 0) > 0 else -0.08)
            return ("music", "volstep", {"delta": d}, "")
    if device != "echo" and (re.search(r"\b(spotify|musik|song|lied|track|playlist)\b", t) or re.fullmatch(r"(pause|weiter|nächster|skip|was läuft( gerade)?|wer singt( das)?)", t)):
        if re.search(r"was (läuft|hör ich|spielt|ist das für ein)|welche[rs]? (song|lied|track)|wer singt|wie heißt (der song|das lied)", t): return ("music", "status", {}, "")
        if re.search(r"\b(nächste[rns]?|skip|skippe?|überspring\w*|anderen? (song|lied))\b", t): return ("music", "next", {}, "")
        if re.search(r"\b(vorherige[rns]?|zurück|letzten? (song|lied) nochmal)\b", t): return ("music", "previous", {}, "")
        mv = re.search(r"lautstärke\s+(?:auf\s+)?(\d{1,3})", t) or re.search(r"(?:auf|zu)\s+(\d{1,3})\s*(?:%|prozent)", t)
        if mv: return ("music", "volume", {"value": min(100, int(mv.group(1))) / 100}, "")
        if re.search(r"\blauter\b", t): return ("music", "volstep", {"delta": .12}, "")
        if re.search(r"\bleiser\b", t): return ("music", "volstep", {"delta": -.12}, "")
        if re.search(r"\b(pause|pausier\w*|stopp\w*|stop|aus|anhalten|ruhe)\b", t): return ("music", "pause", {}, "")
        if re.search(r"\b(weiter|fortsetzen|play|an|abspielen|mach (die )?musik an)\b", t): return ("music", "play", {}, "")
    if device == "echo":
        if re.search(r"^(pause|stopp|halt|musik aus|musik stopp)$", t): return ("echo", "pause", {}, "Pausiert.")
        if re.search(r"^(weiter|fortsetzen|play|musik weiter)$", t): return ("echo", "resume", {}, "Weiter.")
        if re.search(r"(nächster|nächstes|skip)", t): return ("echo", "next", {}, "Nächster.")
        m = re.search(r"lautstärke\s+(?:auf\s+)?(\d+)", t)
        if m: return ("echo", "vol", {"pct": int(m.group(1)) * 10 if int(m.group(1)) <= 10 else int(m.group(1))}, "Okay.")
        if re.search(r"\blauter\b", t): return ("echo", "volstep", {"delta": 10}, "Lauter.")
        if re.search(r"\bleiser\b", t): return ("echo", "volstep", {"delta": -10}, "Leiser.")
        if re.search(r"was läuft|welcher song|welches lied", t): return ("echo", "whatsplaying", {}, "")
    if re.search(r"minecraft|server (läuft|online|status)", t) and re.search(r"(läuft|online|offline|status|wie geht|spieler|an)", t):
        return ("mc", "status", {}, "")
    if re.search(r"\b(gehirn|brain)\b", t) and re.search(r"(zeig|öffne|mach|starte|will|möchte)", t):
        return ("pc", "open_url", {"url": "http://jarvis.local:8080/brain"}, "Hier ist mein Gehirn, Chef.")
    if re.search(r"\b(hud|dashboard|armaturenbrett)\b", t) and re.search(r"(zeig|öffne|mach|starte)", t):
        return ("pc", "open_url", {"url": "http://jarvis.local:8080/hud"}, "Das HUD ist offen, Chef.")
    m = re.search(r"telefon(?:lautstärke)?\s+(lauter|leiser)", t)
    if m:
        g = float(state.get("phone_gain", 1.0)); g = min(2.0, g * 1.3) if m.group(1) == "lauter" else max(0.3, g / 1.3); state.put("phone_gain", round(g, 2))
        return "Am Telefon spreche ich jetzt " + ("lauter" if m.group(1) == "lauter" else "leiser") + ", Chef."
    if re.search(r"(falsch ausgelöst|das war falsch|nicht ich|fehlauslösung|hab dich nicht gerufen)", t):
        return ("pc", "falsch", {}, "Notiert, Chef. Ich werde strenger.")
    if re.search(r"google.*(neu anmelden|anmeldung erneuern|verbinden)", t):
        return ("pc", "google_reauth", {}, "Ich öffne die Google-Anmeldung, Chef. Bitte im Firefox zustimmen.")
    if re.search(r"(zeig|öffne|mach|starte).*(nachrichten|weltlage|weltkarte|world ?monitor)", t) and not re.search(r"(mail|e-mail)", t):
        return ("pc", "news", {"on": True}, "Die Weltlage ist auf dem Schirm, Chef.")
    if re.search(r"(nachrichten|weltlage|world ?monitor).*(schließ|zu|aus|beende)|(schließ|beende).*(nachrichten|weltlage)", t):
        return ("pc", "news", {"on": False}, "Okay, Chef.")
    if re.search(r"^diktat(\s+(an|ein|starten|beginnen))?$|diktiermodus (an|ein)", t): return ("pc", "dictation", {"on": True}, "Diktat läuft, Chef. Sagen Sie „Diktat Ende“, wenn Sie fertig sind.")
    if re.search(r"^(jarvis[, ]*)?(status|systemstatus|läuft alles)\??$", t) or re.search(r"(sag|gib|zeig)\w*.*status", t):
        return ("status", "all", {}, "")
    if re.search(r"\b(licht|lichter|lampe|lampen|beleuchtung|dimm\w*|heller|dunkler)\b", t):
        from jarvis.integrations import lights
        rooms = lights.rooms_from(t) or [lights.DEFAULT_ROOM]
        m = re.search(r"(\d{1,3})\s*(?:prozent|%)", t)
        if re.search(r"welche.*(an|aus|brennen)|was.*(licht|lampe).*(an|brennt)", t): return ("light", "status", {}, "")
        if m: return ("light", "pct", {"rooms": rooms, "pct": int(m.group(1))}, "Erledigt, Chef.")
        if re.search(r"\bheller\b", t): return ("light", "step", {"rooms": rooms, "delta": 25}, "Erledigt, Chef.")
        if re.search(r"\bdunkler\b", t): return ("light", "step", {"rooms": rooms, "delta": -25}, "Erledigt, Chef.")
        if re.search(r"\b(aus|ausschalten|ausmachen|abschalten|runter)\b|mach.*aus", t): return ("light", "off", {"rooms": rooms}, "Erledigt, Chef.")
        if re.search(r"\b(an|ein|einschalten|anmachen|anschalten)\b|mach.*an", t): return ("light", "on", {"rooms": rooms}, "Erledigt, Chef.")
    if re.search(r"\bwetter\b|\btemperatur\b|regnet es|brauche ich (eine )?jacke|wird es (kalt|warm|regnen)", t) and not re.search(r"(münchen|berlin|hamburg|köln|london|wien|zürich|new york|in [A-ZÄÖÜ])", text):
        from jarvis.integrations import briefing
        try: return briefing.weather_day(2 if "übermorgen" in t else 1 if "morgen" in t else 0)
        except Exception: return "Das Wetter erreiche ich gerade nicht, Chef."
    if re.search(r"(welche|was für|laufende?)\s+(timer|wecker|erinnerung(?:en)?)\b|timer.*(laufen|läuft)|was läuft.*(timer|wecker|erinnerung)|wann klingelt", t):
        from jarvis.core import scheduler; return scheduler.list_jobs() if scheduler.sched else "Der Planer läuft nicht, Chef."
    mc = re.search(r"(timer|wecker|erinnerung(?:en)?)\b.{0,40}?\b(abbrechen|löschen|stoppen|ausschalten|entfernen|weg)\b|\b(brich|lösch\w*|stopp\w*|entfern\w*|streich\w*|cancel)\s+(?:\w+\s+){0,2}?(timer|wecker|erinnerung(?:en)?)\b", t)
    if mc:
        from jarvis.core import scheduler
        kind = "timer" if "timer" in t else "wecker" if "wecker" in t else "erinnerung"
        about = re.search(r"erinnerung(?:en)?\s+(?:an|für|zu|zum|zur|wegen)\s+(?:das |den |die |dem |der )?(.+?)(?:\s+(?:löschen|weg|entfernen|abbrechen))?(?:\s+(?:trotzdem|bitte|danke|mal))*$", t)
        if not scheduler.sched: return "Der Planer läuft nicht, Chef."
        plural = re.search(r"\b(alle|timern|wecker alle|erinnerungen)\b", t)
        if not about and not plural:
            same = [j for j in scheduler.sched.get_jobs() if j.func is scheduler.fire and j.args[1] == kind]
            if len(same) > 1: return "Da laufen mehrere, Chef: " + scheduler.list_jobs() + " Welche soll weg? Oder sag „alle löschen“."
        n = scheduler.cancel_all(kind, about.group(1) if about else None)
        word = {"timer": "der Timer", "wecker": "der Wecker", "erinnerung": "die Erinnerung"}[kind]
        return ("Da läuft nichts, was dazu passt, Chef." if not n else f"Erledigt, Chef, {word} ist weg." if n == 1 else f"Erledigt, Chef, {n} Stück gelöscht.")
    mn = re.match(r"(?:notiz|notiere|schreib (?:dir )?auf|merk dir als notiz)[:,]?\s+(.+)", t)
    if mn:
        from jarvis.brain import knowledge; return knowledge.remember("Notiz " + time.strftime("%d.%m."), mn.group(1), area="notizen")
    if re.search(r"(lies|lese|was stand|zeig)\w*.*(meine )?notizen", t):
        from jarvis.brain import knowledge; r = knowledge.search("notiz", k=4, maxchars=600)
        return speakable(r, 400) or "Sie haben keine Notizen, Chef."
    from jarvis.core import tasks as _tk
    mnight = re.match(r"(?:heute nacht|über nacht|nachtschicht|nachtauftrag)[:,]?\s+(.{6,})", text.strip(), re.I)
    if mnight: return _tk.add(mnight.group(1), "night")
    mnow = re.match(r"(?:auftrag|hintergrundauftrag|im hintergrund)[:,]\s*(.{6,})", text.strip(), re.I) or re.match(r"(?:recherchier\w*|finde? heraus|vergleich\w*)\s+(?:mir\s+)?(?:mal\s+)?(?:im hintergrund|nebenbei)\s+(.{6,})", text.strip(), re.I)
    if mnow: return ("task_now", mnow.group(1), {}, "")
    if re.search(r"(was machst du gerade|welche aufträge|auftragsstatus|wie weit bist du mit|was läuft (gerade )?im hintergrund|(was steht )?(in der )?nachtschicht( an)?$)", t): return _tk.status_text()
    mc2 = re.search(r"(?:brich|stopp|lösch)\w*\s+(?:den\s+)?auftrag\s+(?:nr\.?\s*)?(\d+)", t)
    if mc2: return _tk.cancel(mc2.group(1))
    if re.search(r"wochenrückblick|wochenübersicht|rückblick auf die woche", t): return ("proactive", "weekly", {}, "")
    if re.search(r"reisemodus (aus|beenden|ende)|ich bin (wieder )?(zurück|zuhause|da)\b", t) and "reisemodus" in t:
        from jarvis.core import state; state.put("away_until", ""); return "Reisemodus aus, Chef. Die Schule melde ich wieder."
    mrm = re.search(r"reisemodus.*?(?:bis|an)\s*(.*)", t) or re.search(r"ich bin (?:bis|im schullandheim bis)\s+(.+?)\s+(?:weg|verreist|im schullandheim)", t)
    if mrm and "reisemodus" in t:
        from jarvis.integrations import schedule; d = schedule.parse_date(mrm.group(1) or "")
        if not d: return "Bis wann, Chef? Sag zum Beispiel: Reisemodus bis Freitag."
        from jarvis.core import state; state.put("away_until", d.isoformat()); return f"Reisemodus an bis {schedule.spoken_date(d)}, Chef. Keine Schulmeldungen, keine Schul-Anrufe."
    from jarvis.core import topics
    mbp = re.search(r"(jarvis|dein|eigene)\w*[- ]?whatsapp.*?(kopp|verbind|verknüpf).*?(\+?\d[\d\s/-]{7,})", raw, re.I) or re.search(r"(kopp|verbind|verknüpf)\w*\s+(dein|jarvis)\w*[- ]?whatsapp.*?(\+?\d[\d\s/-]{7,})", raw, re.I)
    if mbp: return ("wa", "botpair", {"phone": re.sub(r"[^\d+]", "", mbp.group(3))}, "")
    if re.search(r"(meldungen|benachrichtigungen|nachrichten von dir)", t) and re.search(r"(über|per|auf|in) (telegram|whatsapp)", t):
        return ("wa", "channel", {"ch": "telegram" if "telegram" in t else "auto"}, "")
    if re.search(r"whatsapp", t) and re.search(r"(kopp|verbind|verknüpf|einricht|anmeld)", t) and not re.search(r"\bist\b", t): return ("wa", "pair", {}, "")
    if re.fullmatch(r"(ist )?whatsapp (verbunden|status|da)\??", t): return ("wa", "status", {}, "")
    if re.search(r"(bestätigungs(anruf|modus|code)|verifizierungs(anruf|code)|code.?anruf)", t) and not re.search(r"\b(aus|stopp|beend)", t):
        from jarvis.core import state as _vs; _vs.put("verify_until", time.time() + 900)
        return "Bestätigungsmodus ist an, Chef, für 15 Minuten. Der nächste Anruf auf meiner Nummer wird angenommen, ich höre still zu und schicke Ihnen den Code."
    if re.search(r"bestätigungs(anruf|modus)", t):
        from jarvis.core import state as _vs; _vs.put("verify_until", 0); return "Bestätigungsmodus ist aus, Chef."
    mvn = re.match(r"(?:schick|schicke|sende|send|mach|nimm)\w*\s+(?:mal\s+)?(?:dem\s+|der\s+|an\s+)?(.+?)\s+(?:eine\s+|ne\s+|n\s+)?(?:sprachnachricht|sprachnachi?richt|voice|audio)\w*\s*(?:auf\s+whatsapp\s*|per\s+whatsapp\s*)?[:,]?\s*(?:mit\s+|:)?\s*(.+)", raw, re.I) or re.match(r"sprachnachricht\s+an\s+(.+?)\s*[:,]\s*(.+)", raw, re.I)
    if mvn and len(mvn.group(2)) > 1: return ("wa", "voice", {"to": mvn.group(1).strip(), "text": mvn.group(2).strip()}, "")
    mwa = re.match(r"(?:schreib|schreibe|sag|sage|schick|schicke)\w*\s+(?:mal\s+)?(?:dem\s+|der\s+|an\s+)?(.+?)\s+(?:auf|per|über|bei|in)\s+whatsapp\s*[:,]?\s*(?:dass\s+|:)?\s*(.+)", raw, re.I)
    if mwa and len(mwa.group(2)) > 1: return ("wa", "send", {"to": mwa.group(1).strip(), "text": mwa.group(2).strip()}, "")
    tp = topics.handle(t)
    if tp: return tp
    pc = _pc_intent(t) if (device == "pc" or re.search(r"\b(am|auf dem|auf meinem|beim) pc\b", t)) else None
    if pc: return pc
    from jarvis.core import confirm
    c = confirm.handle(text)
    if c: return c
    from jarvis.brain import knowledge
    if re.search(r"(was gibt(?:'?s| es)? neues|was steht (heute |morgen |übermorgen )?an|was ist (heute |morgen |übermorgen )?los|was habe ich (heute |morgen |übermorgen )?alles|was geht (heute |morgen )?ab)\??$", t):
        from jarvis.integrations import schedule as _so
        _d = _so.parse_date(text) or n.date()
        return ("sched", "overview", {"date": _d.isoformat()}, "")
    if re.search(r"\b(probe|proben|schulaufgabe|schulaufgaben|test|tests|klausur|klausuren|kurzarbeit|ex|exen|stegreifaufgabe|leistungsnachweis)\b", t) and re.search(r"(wann|welche|habe ich|schreibe|steht|stehen|anstehen)", t):
        return ("sched", "exams", {}, "")
    if re.search(r"hausaufgabe", t) and re.search(r"(welche|habe ich|was|offen|stehen|gibt)", t): return ("sched", "homework", {}, "")
    if re.search(r"(stundenplan|unterricht|stunden|schule|schulfrei|ausfall|vertretung)", t):
        from jarvis.integrations import schedule
        d = schedule.parse_date(text)
        if d: return ("sched", "timetable", {"date": d.isoformat()}, "")
    if re.search(r"\b(plane?n?|überblick|zusammenfass\w*|analysier\w*|organisier\w*|vorschlag\w*)\b", t) and re.search(r"(kalender|termin|woche|stundenplan|schule|tag)", t): return None     # komplex -> ChatGPT mit Kalender-Werkzeugen
    if re.search(r"\b(termin|kalender|geburtstag|eintrag\w*)\b", t) and re.search(r"\b(stell\w*|trag\w*|leg\w*|erstell\w*|mach\w*|setz\w*|schreib\w*|speicher\w*|neuen?|eintragen)\b", t) and not re.search(r"(wann|welche|habe ich|gibt es|was für|lösch|streich|entfern|verschieb|steht|stehen|woche|plane|überblick)", t) and schedule_ev(text):
        from jarvis.integrations import schedule, google
        ev = schedule.parse_new_event(text)
        try:
            if ev[2]: google.create_allday(ev[0], ev[1])
            else: google.create_event(ev[0], ev[1])
        except Exception: return "Den Kalender erreiche ich gerade nicht, Chef."
        if ev[2]: return f"Eingetragen, Chef: {ev[0]}, {schedule.spoken_date(ev[1])}, ganztägig."
        return f"Eingetragen, Chef: {ev[0]}, {schedule.spoken_date(ev[1].date())} um {schedule.spoken_time(ev[1].time())}."
    if re.search(r"\b(termin|termine)\b", t) and (re.search(r"(habe ich|stehen|steht|gibt es|welche|was für|was)", t) or re.search(r"\d{1,2}\.\s?\d{1,2}\.?|\d{1,2}\.?\s*(januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember)", t)) and not re.search(r"(trag|leg|erstell|lösch|streich|entfern)", t):
        from jarvis.integrations import schedule
        rng = None
        mr = schedule.month_range(t) if not re.search(r"\d\.", t) else None
        if mr: rng = mr
        elif re.search(r"diese woche", t):
            a = dt.date.today()
            if a.weekday() >= 5: a = a + dt.timedelta(days=7 - a.weekday())
            rng = (a, a + dt.timedelta(days=6 - a.weekday()))
        elif re.search(r"nächste woche", t): a = dt.date.today() + dt.timedelta(days=7 - dt.date.today().weekday()); rng = (a, a + dt.timedelta(days=6))
        elif re.search(r"(nächsten?|kommenden?) (\d+|zwei|drei) (tage|wochen|monate)", t): rng = (dt.date.today(), dt.date.today() + dt.timedelta(days=30))
        else:
            d = schedule.parse_date(text)
            if d and not re.search(r"\b(heute|morgen)\b", t): rng = (d, d)
        if rng: return ("sched", "appointments", {"a": rng[0].isoformat(), "b": rng[1].isoformat()}, "")
    if re.search(r"\b(kalender|termin|termine)\b", t):
        from jarvis.integrations import google
        try:
            m = re.search(r"(?:trag|leg|erstell|mach)\w*\s+(?:mir\s+)?(?:einen?\s+)?termin\s+(.+?)\s+(?:für|am|morgen|heute|um)\s+(.+)", t)
            if m or re.search(r"(trag|leg).*termin.*ein", t):
                import dateparser
                title_m = re.search(r"termin\s+(?:für\s+|am\s+)?(.*?)(?:\s+(?:morgen|heute|übermorgen|um|am)\b.*)?$", t)
                tt = re.sub(r"(\d{1,2}) uhr (\d{1,2})", r"\1:\2", t); tt = re.sub(r"(\d{1,2}) uhr", r"\1:00", tt)
                when = dateparser.parse(re.search(r"((?:heute|morgen|übermorgen)?\s*(?:um\s*)?\d{1,2}:\d{2})", tt).group(1), languages=["de"], settings={"PREFER_DATES_FROM": "future", "TIMEZONE": "Europe/Berlin", "RETURN_AS_TIMEZONE_AWARE": True})
                title = (title_m.group(1) if title_m and title_m.group(1) else "Termin").strip().capitalize()
                return google.create_event(title, when)
            if re.search(r"(lösch|streich|entfern)\w*", t):
                q = re.sub(r"\b(lösch\w*|streich\w*|entfern\w*|termin|den|die|bitte|ähm|äh)\b", " ", t).strip()
                ev = google.find_event(q) if q else None
                if not ev and not re.search(r"\d|[a-zäöü]{3,}", q):
                    up = google.upcoming_events(3)
                    if len(up) == 1: ev = up[0]
                    elif up: return "Welchen Termin meinen Sie, Chef? " + "; ".join(f"{e['title']} ({_ev_when(e)})" for e in up[:5]) + "."
                if not ev: return "Den Termin finde ich nicht, Chef. Sag mir am besten Titel oder Uhrzeit."
                return confirm.request(f"Ich würde den Termin „{ev['title']}“ am {_ev_when(ev)} löschen.", lambda: google.delete_event(ev["id"]))
            from jarvis.integrations import schedule as _sch; day = _sch.parse_date(text)
            if not day or not explicit_day(t) or len(t.split()) > 9: return None          # unklar oder komplex -> ChatGPT mit Kalender-Werkzeugen
            return f"{['Montag','Dienstag','Mittwoch','Donnerstag','Freitag','Samstag','Sonntag'][day.weekday()]}: " + google.speak_events(google.day_events(day)) + "."
        except Exception as e: return "Den Kalender erreiche ich gerade nicht, Chef."
    if re.search(r"\b(code|codes|bestätigungscode|verifizierungscode|einmalcode|anmeldecode|sicherheitscode|tan|otp)\b", t) and re.search(r"\b(sag|sagen|nenn|gib|schick|lies|les|wie lautet|was ist|was war|welche[rns]?|brauch|hast du|kam|gekommen|neueste|letzte|aktuelle|von|vom|kannst du)\b", t) \
            and not re.search(r"(bestätigungs(anruf|modus)|code.?anruf|voice.?cod|programmier|schreib\w* (mir )?(einen |ein )?(code|skript))", t):
        from jarvis.integrations import google
        hm = re.search(r"\b(?:von|vom|bei|für)\s+(?:der\s+|dem\s+|den\s+)?([\w.-]+)", t)
        hint = hm.group(1) if hm and hm.group(1) not in ("mir", "mich", "heute", "gerade", "eben", "mail", "email") else ""
        try: r = google.latest_code(hint, hours=24 if hint else 3)
        except Exception: return "Gmail erreiche ich gerade nicht, Chef."
        if not r: return f"In den letzten {'24' if hint else 'drei'} Stunden ist keine Mail mit Code{(' von ' + hint) if hint else ''} gekommen, Chef."
        who, c, age = r; when = "gerade eben" if age < 2 else f"vor {age} Minuten" if age < 90 else f"vor {round(age / 60)} Stunden"
        if device in ("phone", "pc", "echo"): return f"Der Code von {who} lautet: " + ", ".join(" ".join(c[i:i + 3]) for i in range(0, len(c), 3)) + f". Kam {when}."
        return f"Code von {who} ({when}):\n\n{c}"
    m = re.match(r"(?:antworte|schreib|schreibe)\w*\s+(?:auf\s+)?(?:die\s+)?(?:mail|e-?mail|nachricht)\s+von\s+(.+?)\s+(?:mit|dass|und sag(?:e)?(?: ihm| ihr)?(?: dass)?)\s+(.+)", t)
    if m: return ("mail", "reply", {"who": m.group(1), "instr": m.group(2)}, "")
    m = re.match(r"(?:lies|lese|was steht in)\w*\s*(?:mir\s+)?(?:die\s+)?(?:mail|e-?mail|nachricht)\s+von\s+(.+?)(?:\s+vor)?$", t)
    if m: return ("mail", "read", {"who": m.group(1)}, "")
    if re.search(r"(was wichtiges in meinen mails|neue mails|wichtige mails|posteingang)", t):
        from jarvis.integrations import google
        try: ms = google.unread_overview(5)
        except Exception: return "Gmail erreiche ich gerade nicht, Chef."
        return ("Nichts Neues, Chef." if not ms else f"{len(ms)} neue Mails: " + "; ".join(f"{m['from']}, {m['subject']}" for m in ms[:3]) + ".")
    if re.search(r"briefing", t):
        from jarvis.integrations import briefing
        try: return briefing.build()
        except Exception: return "Das Briefing klappt gerade nicht, Chef."
    if re.search(r"(stundenplan|unterricht|schule|ausfall|vertretung|fällt .* aus)", t) and explicit_day(t) and len(t.split()) <= 9:
        from jarvis.integrations import edupage
        from jarvis.integrations import schedule as _sch; day = _sch.parse_date(text) or (n.date() + dt.timedelta(days=1 if "morgen" in t and "übermorgen" not in t else 2 if "übermorgen" in t else 0))
        try: return edupage.summary_for(day)
        except Exception: return "EduPage ist gerade nicht erreichbar, Chef."
    from jarvis.integrations import presence as _pr, energy as _en, wakecall as _wc
    from jarvis.core import actions as _act
    if re.search(r"^(jarvis[, ]+)?(not.?aus|notstopp|stopp alles|stop alles|halt alles|hör auf mit allem)( an| aktivieren)?$", t): return _act.halt(True)
    if re.search(r"^(jarvis[, ]+)?(not.?aus (aus|aufheben|beenden|deaktivieren)|mach (wieder )?weiter mit allem|du darfst wieder|alles wieder an)$", t): return _act.halt(False)
    if re.search(r"was hast du (heute|alles|heute alles) (gemacht|erledigt|getan)|aktionsprotokoll|was hast du von dir aus", t): return _act.today_text(spoken=device in ("phone", "pc", "echo"))
    from jarvis.integrations import lists as _li
    if re.search(r"(bescheid|melde?|sag).{0,40}(neue[sn]?|nächste[sn]?) minecraft.?(update|version)|minecraft.?(update|version)s? (überwach|beobacht)", t):
        from jarvis.integrations import watch as _wt; return _wt.add("minecraft", "minecraft", label="Minecraft-Updates")
    mw = re.search(r"(?:github\.com/)?([\w.-]+/[\w.-]+)", raw) if re.search(r"(überwach|beobacht|bescheid|folge|verfolg).{0,60}(repo|github|release)", t) or "github.com/" in raw else None
    if mw and re.search(r"(überwach|beobacht|bescheid|verfolg|folge)", t):
        from jarvis.integrations import watch as _wt; return _wt.add("github", mw.group(1).removesuffix(".git"), label=f"GitHub {mw.group(1)}")
    mw = re.search(r"(https?://\S+)", raw)
    if mw and re.search(r"(überwach|beobacht|bescheid|melde)", t):
        from jarvis.integrations import watch as _wt
        cond = re.search(r"(?:wenn|sobald|falls)\s+(.+)$", re.sub(r"https?://\S+", "", raw), re.I)
        lab = re.sub(r"^www\.", "", mw.group(1).split("/")[2])
        c = cond.group(1).strip(" .!") if cond else ""
        if re.search(r"(sich (was|etwas|da was)? ?ändert|was neues|änderung|neu ist)", c, re.I): c = ""
        return _wt.add("web", mw.group(1).rstrip(".,!)"), c, label=lab)
    if re.search(r"(was|welche).{0,20}(beobachtest|überwachst|überwachungen)", t):
        from jarvis.integrations import watch as _wt; return _wt.describe()
    mw = re.search(r"(?:hör auf|stopp|beende|lösch)\w*\s+(?:die\s+)?(?:überwachung|beobachtung)?\s*(?:nr\.?\s*|nummer\s*)?(.+?)(?:\s+zu (?:beobachten|überwachen))?$", t) if re.search(r"überwach|beobacht", t) else None
    if mw:
        from jarvis.integrations import watch as _wt; return _wt.remove(mw.group(1))
    mli = re.search(r"\b(?:erstell|mach|schreib)\w*\s+(?:mir\s+)?(?:eine\s+)?packliste\s+(?:für\s+)?(.+)$", t) or re.match(r"packliste\s+(?:für\s+)?(.+)$", t)
    if mli: return ("packlist", mli.group(1).strip(" .!?"), {}, "")
    mli = re.search(r"^(?:schreib|setz|pack|tu|füg|trag)\w*\s+(.+?)\s+(?:auf|zur|zu|in)\s+(?:die |meine |der |unsere )?(\w*)\s*liste(?:\s+(?:drauf|ein|hinzu))?$", t)
    if mli: return _li.add(_li.split_items(mli.group(1)), mli.group(2) or "einkauf")
    mli = re.match(r"(?:wir brauchen|ich brauche|uns fehlt|es fehlt)\s+(?:noch\s+)?(.+?)(?:\s+(?:aus dem|vom|beim)\s+(?:laden|supermarkt|edeka))?$", t)
    if mli and not re.search(r"\b(hilfe|zeit|ruhe|geld|idee)\b", t): return _li.add(_li.split_items(mli.group(1)), "einkauf")
    mli = re.match(r"(?:hab|habe|ich hab|ich habe)\s+(?:die |den |das )?(.+?)\s+(?:gekauft|geholt|gepackt|eingepackt|besorgt)$", t) or re.search(r"(?:streich|lösch|entfern)\w*\s+(.+?)\s+(?:von|aus)\s+der\s+\w*\s*liste", t)
    if mli: return _li.remove_any(_li.split_items(mli.group(1)))
    if re.search(r"(einkauf erledigt|einkaufs?liste (leeren|löschen|leer machen))", t): return _li.clear("einkauf")
    mli = re.search(r"(?:was steht|zeig|lies|was ist)\w*\s+(?:mir\s+)?(?:auf|in)?\s*(?:der |meiner |die |meine )?(\w*)\s*liste|^(\w*)liste\??$|was muss ich (einkaufen|kaufen|besorgen)", t)
    if mli and re.search(r"liste|einkaufen|kaufen|besorgen", t):
        nm = (mli.group(1) or mli.group(2) or "einkauf") if mli.lastindex and mli.lastindex < 3 else "einkauf"
        return _li.show(nm, spoken=device in ("phone", "pc", "echo"))
    if re.search(r"\b(dein|deine[ns]?|jarvis)\s+(aktuelle[ns]?\s+)?(profilbild|profilfoto|pb|avatar)\b", t) and re.search(r"\b(schick|send|zeig|gib|wie sieht|kannst du)\w*", t):
        return ("pfpget", None, {}, "")
    mvx = re.search(r"\b(?:nimm|nutz|benutz|wechsel|stell|änder)\w*\s+(?:(?:mal|wieder|bitte|die|deine|eine)\s+)*(?:telefon)?stimme\s+(?:auf\s+|zu\s+)?(.+)$", t) or re.search(r"\b(?:nimm|nutz)\w*\s+(?:wieder\s+)?(?:die\s+)?(alte)\s+stimme", t)
    if mvx:
        from jarvis.voice import eleven as _el
        want = mvx.group(1).strip(" .!")
        from jarvis.core import state as _st
        if want in ("alte", "die alte", "google", "normale"): _st.put("el_voice", ""); return "Okay, am Telefon wieder die alte Stimme."
        try: vs = _el.voices()
        except Exception: return "ElevenLabs erreiche ich gerade nicht, Chef."
        hit = [v for v in vs if want.lower() in v["name"].lower()]
        if not hit: return "Die Stimme finde ich nicht, Chef. Verfügbar: " + ", ".join(v["name"].split(" -")[0] for v in vs[:12]) + "."
        _st.put("el_voice", hit[0]["id"]); return f"Erledigt, am Telefon spreche ich jetzt mit {hit[0]['name'].split(' -')[0]}."
    if re.search(r"wer hat (mir )?(geschrieben|whatsapp|auf whatsapp)|neue (whatsapp|whatsapps|nachrichten)|ungelesene (nachrichten|whatsapp)|hab(e)? ich (neue |ungelesene )?(nachrichten|whatsapp)|was (gibt'?s|gibts) neues (auf|bei) whatsapp|hat (mir )?(jemand|wer) geschrieben", t):
        return ("wainbox", device in ("phone", "pc", "echo"), {}, "")
    m = re.search(r"\b(?:such|zeig|schick|find|gib)\w*\s+(?:mir\s+)?(?:mal\s+)?(?:bitte\s+)?(ein|eins|n|\d|zwei|drei|vier|ein paar|paar)?\s*(bild|bilder|foto|fotos|pic|pics)\s+(?:von|vom|von der|von dem|zu|zum|mit|aus)\s+(.+)", text, re.I)
    if m:
        k = (m.group(1) or "").lower(); nn = {"zwei": 2, "drei": 3, "vier": 4, "ein paar": 3, "paar": 3}.get(k) or (int(k) if k.isdigit() else (3 if m.group(2).lower() in ("bilder", "fotos", "pics") else 1))
        return ("imgsearch", m.group(3).strip(" .!?"), min(4, nn), "")
    if re.search(r"\b(bin ich|ist der boss)\s+(gerade\s+)?(zu ?hause|daheim)\b|wann bin ich (heim|nach hause)gekommen", t): return _pr.describe()
    HOME = r"(?:nach hause|heim|zu ?hause|daheim)\s*(?:komme|bin|ankomme)|heimkomme"
    LEAVE = r"(?:losgehe|weggehe|gehe|das haus verlasse|aus dem haus gehe|los bin)"
    for kind, rx in (("home", HOME), ("leave", LEAVE)):
        m = re.search(rf"erinner\w* mich,?\s+(?:wenn|sobald) ich (?:{rx}),?\s+(?:an |daran,?\s+|dass )?(.+)", text, re.I) or re.search(rf"erinner\w* mich\s+(?:an |daran,?\s+|dass )?(.+?),?\s+(?:wenn|sobald) ich (?:{rx})\b", text, re.I)
        if m: return _pr.add_place_reminder(kind, m.group(1).strip(" .!"))
    mreg = re.search(r"erinner\w* mich,?\s+(?:wenn|sobald) ich (?:bei|beim|bei der|in der|im|am|an der|in|zum|zur)\s+(.+?)\s+(?:bin|ankomme|angekommen bin)\b,?\s+(?:an |daran,?\s+|dass )?(.+)", text, re.I) \
        or re.search(r"erinner\w* mich\s+(?:an |daran,?\s+|dass )?(.+?),?\s+(?:wenn|sobald) ich (?:bei|beim|bei der|in der|im|am|an der|in|zum|zur)\s+(.+?)\s+(?:bin|ankomme)\b", text, re.I)
    if mreg:
        a, b = mreg.group(1), mreg.group(2)
        region, what = (a, b) if re.search(r"(?:wenn|sobald) ich (?:bei|beim|bei der|in der|im|am|an der|in|zum|zur)\s+" + re.escape(a), text, re.I) else (b, a)
        return _pr.add_region_reminder("enter", region, what.strip(" .!"))
    mreg = re.search(r"erinner\w* mich,?\s+(?:wenn|sobald) ich (?:die |den |das )?(\w+) verlasse,?\s+(?:an |daran,?\s+|dass )?(.+)", text, re.I)
    if mreg: return _pr.add_region_reminder("leave", mreg.group(1), mreg.group(2).strip(" .!"))
    mpl = re.search(r"(?:speicher|merk dir|trag)\w*\s+(?:diesen|den|meinen)?\s*(?:ort|platz|standort|position)\s+(?:hier\s+)?als\s+(.+?)(?:\s+ein)?$", t) or re.search(r"(?:speicher|merk dir)\w*\s+hier\s+als\s+(.+?)$", t)
    if mpl:
        from jarvis.integrations import location as _loc; return _loc.save_here(mpl.group(1).strip(" .!").title())
    mpl = re.search(r"(?:trag|speicher|leg)\w*\s+(?:den |die |das )?(?:ort\s+)?(.+?)\s+(?:als ort\s+)?(?:mit (?:der )?adresse|an (?:der )?adresse|bei|in|:)\s+(.+?)\s*(?:ein|an)?$", t) if re.search(r"\b(ort|orte|adresse)\b", t) else None
    if mpl:
        from jarvis.integrations import location as _loc
        name, addr = mpl.group(1).strip(" .").title(), mpl.group(2).strip(" .")
        try: g = _loc.geocode(addr)
        except Exception: return "OpenStreetMap erreiche ich gerade nicht, Chef."
        if not g: return f"Die Adresse „{addr}“ finde ich nicht, Chef."
        _loc.add_place(name, g[0], g[1], addr=g[2]); return f"Eingetragen, Chef: „{name}“ – {g[2]}."
    if re.search(r"(welche|meine|zeig\w*).{0,15}\borte\b", t):
        from jarvis.integrations import location as _loc; return _loc.list_places()
    mpl = re.search(r"(?:lösch|entfern)\w*\s+(?:den |die |das )?ort\s+(.+)$", t)
    if mpl:
        from jarvis.integrations import location as _loc; return "Gelöscht, Chef." if _loc.remove_place(mpl.group(1).strip(" .")) else "Den Ort hab ich nicht, Chef."
    if re.search(r"\bwo bin ich\b|wie weit (bin ich|ist es) (von|bis) (zu ?hause|daheim|nach hause)", t):
        from jarvis.integrations import location as _loc; return _loc.describe("wo")
    if re.search(r"wann bin ich (zu ?hause|daheim|da)|wie lange (noch |brauch\w* ich )?(bis|nach) (nach hause|heim|zu ?hause)", t):
        from jarvis.integrations import location as _loc; return _loc.describe("eta")
    if re.search(r"\b(strom|watt|kilowatt|energieverbrauch)\b", t) and re.search(r"(wie ?viel|was|verbrauch|zieh|gerade|jetzt|heute)", t):
        return _en.describe("today" if re.search(r"\bheute\b|tag", t) else "now")
    if re.search(r"was weißt du (alles )?über mich", t):
        return knowledge.about_me(spoken=device in ("pc", "echo", "phone"))
    _w = _wc.parse(text)
    if _w:
        from jarvis.core import scheduler as _s
        if _s.sched: return _wc.schedule(_w)
    m = re.match(r"(?:merk dir|merke dir|speicher)[:,]? (?:dass )?(.+)", t)
    if m: return knowledge.remember(m.group(1).split()[0], m.group(1))
    m = re.match(r"vergiss (alles über )?(?:das mit |dass )?(.+)", t)
    if m: return knowledge.forget(m.group(2)) if m.group(1) else knowledge.forget_fact(m.group(2))
    m = re.match(r"was weißt du über (.+)", t)
    if m:
        r = knowledge.search(m.group(1), k=2, maxchars=500)
        return speakable(r, 300) or "Dazu habe ich nichts gespeichert, Chef."
    from jarvis.core import scheduler
    if scheduler.sched:
        r = scheduler.parse(text)
        if r: return r
    return None


APPS = {"firefox": "firefox", "browser": "firefox", "dolphin": "dolphin", "dateimanager": "dolphin", "terminal": "konsole", "konsole": "konsole", "spotify": "spotify", "discord": "discord",
        "chatgpt": "chatgpt", "einstellungen": "einstellungen", "kate": "kate", "editor": "kate"}
NUMS = {"eins": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8}
def _workspace_plan(t: str):
    if "desktop" not in t: return None
    pairs = re.findall(r"(?:desktop\s+)?(\d|eins|zwei|drei|vier|fünf|sechs)\s+([a-zäöüß]+)", t)
    plan = [[NUMS.get(n, n) if not str(n).isdigit() else int(n), APPS[a]] for n, a in pairs if a in APPS]
    return plan if len(plan) >= 2 else None

def _pc_intent(t: str):
    mv = re.match(r"(?:öffne|starte)\s+(\w+)\s+und\s+(?:bau|mach|schreib|erstell|änder|fix|bring|füg|ergänz|bau mir|programmier|implementier)\w*\s*(.*)", t)
    if mv and mv.group(1) not in APPS and len(t.split()) >= 5:
        task = (mv.group(0).split(" und ", 1)[1]).strip()
        return ("pc", "voice_code", {"project": mv.group(1), "task": task}, f"Verstanden, Chef. Ich starte Codex in {mv.group(1)}.")
    wp = _workspace_plan(t)
    if wp: return ("pc", "workspaces", {"plan": wp}, "Ihre Desktops sind eingerichtet, Chef.")
    """('pc', action, args, antwort) -> app.py fuehrt es auf dem PC aus."""
    m = re.search(r"(?:öffne|starte|mach)\s+(?:mir\s+)?(?:den\s+|die\s+|das\s+)?(\w+)\s*(?:auf)?$", t)
    if m and m.group(1) in APPS: return ("pc", "open_app", {"name": APPS[m.group(1)]}, "Erledigt, Chef.")
    m = re.search(r"desktop\s+(\w+)", t)
    if m and re.search(r"(wechsel|geh|zeig|gehe|schalte|auf)", t):
        n = int(m.group(1)) if m.group(1).isdigit() else NUMS.get(m.group(1))
        if n: return ("pc", "desktop", {"n": n}, f"Desktop {n}, Chef.")
    if re.search(r"(nächster|rechter|nächsten) desktop", t): return ("pc", "desktop_step", {"delta": 1}, "Bitte, Chef.")
    if re.search(r"(vorheriger|linker|vorherigen) desktop", t): return ("pc", "desktop_step", {"delta": -1}, "Bitte, Chef.")
    if re.search(r"screenshot|bildschirmfoto", t): return ("pc", "screenshot", {"mode": "full"}, "Screenshot gemacht, Chef.")
    m = re.search(r"lautstärke\s+(?:auf\s+)?(\d+)", t)
    if m: return ("pc", "volume", {"pct": int(m.group(1))}, f"Lautstärke {m.group(1)}.")
    if re.search(r"\b(lauter)\b", t): return ("pc", "volume", {"delta": 10}, "Lauter.")
    if re.search(r"\b(leiser)\b", t): return ("pc", "volume", {"delta": -10}, "Leiser.")
    if re.search(r"^(pause|musik pause|musik anhalten)$", t): return ("pc", "media", {"cmd": "pause"}, "Pausiert.")
    if re.search(r"^(weiter|musik weiter|play|abspielen)$", t): return ("pc", "media", {"cmd": "play"}, "Weiter geht's.")
    if re.search(r"(nächster song|nächstes lied|skip)", t): return ("pc", "media", {"cmd": "next"}, "Nächster Titel.")
    m = re.match(r"schreib(?:e)?\s+(.+)", t)
    if m: return ("pc", "type", {"text": m.group(1)}, "Getippt, Chef.")
    if re.search(r"gestensteuerung\s+(an|ein)", t): return ("pc", "gestures", {"on": True}, "Gestensteuerung ist an.")
    if re.search(r"gestensteuerung\s+aus", t): return ("pc", "gestures", {"on": False}, "Gestensteuerung ist aus.")
    return None
