"""Gehirn-Graph: alles, was Jarvis ueber den Chef weiss, als Knoten + Verbindungen fuer die 3D-Ansicht (/brain). Keine Geheimnisse (Tokens/Passwoerter) - nur Wissen, Plaene, Gespraeche, Zustand."""
import datetime as dt, json, re, time, logging, zoneinfo
from pathlib import Path
from jarvis.core import state
from jarvis.core.config import CFG, DATA
log = logging.getLogger("jarvis.brain3d"); TZ = zoneinfo.ZoneInfo("Europe/Berlin")
REGIONS = {
    "ich":        {"label": "Ich & Vorlieben",        "color": "#ffffff"},
    "wissen":     {"label": "Wissen & Projekte",      "color": "#5ad1ff"},
    "schule":     {"label": "Schule",                 "color": "#ffd166"},
    "kalender":   {"label": "Termine & Pläne",        "color": "#9b8cff"},
    "zuhause":    {"label": "Zuhause",                "color": "#5dffb0"},
    "gespraeche": {"label": "Gespräche",              "color": "#ff7ab8"},
    "system":     {"label": "Verbindungen & Zustand", "color": "#ff9f43"},
    "mails":      {"label": "Mails",                  "color": "#c9a7ff"},
}
AREA = {"projekte": "wissen", "plaene": "kalender", "entscheidungen": "wissen", "notizen": "wissen", "schule": "schule", "vorlieben": "ich", "personen": "ich"}
STOP = set("dass wird auch noch eine einen einem sind nicht oder aber wenn dann sein ihre ihren haben wurde diese dieser jarvis boss kein keine ".split())
_cache = {"t": 0, "data": None}

def _node(nodes, id, label, region, text, size=1.0, meta=""):
    nodes.append({"id": id, "label": label[:60], "region": region, "text": (text or "").strip()[:6000], "size": size, "meta": meta})

def _safe(f, default=""):
    try: return f()
    except Exception as e: log.warning("brain %s: %s", getattr(f, "__name__", "?"), str(e)[:80]); return default

def _knowledge(nodes):
    root = DATA / "brain"
    for f in sorted(root.glob("*/*.md")):
        area = f.parent.name; body = f.read_text(errors="ignore"); title = (re.search(r"^#\s*(.+)", body, re.M) or [None, f.stem])[1]
        upd = dt.datetime.fromtimestamp(f.stat().st_mtime, TZ).strftime("%d.%m.%Y %H:%M")
        _node(nodes, f"k:{area}/{f.stem}", title, AREA.get(area, "wissen"), body, 1.2, f"Wissensbasis · {area} · geändert {upd}")

def _persona(nodes):
    sp = (Path(__file__).parent.parent / "brain" / "system_prompt.md").read_text(errors="ignore")
    _node(nodes, "p:persona", "Persönlichkeit", "ich", sp, 1.4, "Systemprompt: so denke und spreche ich")
    _node(nodes, "p:anrede", "Anrede: " + str(CFG.get("anrede", "Chef")), "ich", f"Ich spreche dich mit „{CFG.get('anrede', 'Chef')}“ an, duze dich, antworte kurz und ehrlich.", 0.9)
    ort = CFG.get("ort", {}); _node(nodes, "p:ort", "Wohnort", "ich", f"Wetter und Zeit richten sich nach: {ort.get('name', '?')} (Zeitzone {CFG.get('timezone', 'Europe/Berlin')}).", 0.9)
    mt = state.get("muted_topics", [])
    _node(nodes, "p:stumm", "Themen stumm", "ich", ("Ich melde nichts wegen: " + ", ".join(mt) + ".") if mt else "Ich melde zu allen Themen.", 0.8, "„Melde nichts mehr wegen …“")
    away = state.get("away_until", "")
    if away: _node(nodes, "p:reise", "Reisemodus", "ich", f"Reisemodus bis {away}: keine Schulmeldungen, keine Schul-Anrufe.", 0.9)

def _calendar(nodes):
    from jarvis.integrations import schedule
    today = dt.date.today()
    _node(nodes, "c:termine", "Termine (3 Wochen)", "kalender", _safe(lambda: schedule.appointments_text(today, today + dt.timedelta(days=21))), 1.3, "Google Kalender + EduPage")
    _node(nodes, "c:proben", "Proben & Tests", "kalender", _safe(schedule.exams_text), 1.3, "EduPage + Kalender")
    _node(nodes, "c:hausaufgaben", "Hausaufgaben", "kalender", _safe(schedule.homework_text), 1.1, "EduPage")
    from jarvis.core import scheduler
    if scheduler.sched: _node(nodes, "c:timer", "Wecker & Erinnerungen", "kalender", _safe(scheduler.list_jobs), 1.0, "geplante Aufgaben")
    q = state.get("night_q", []); _node(nodes, "c:nacht", "Nachtschicht", "kalender", ("\n".join("• " + x["t"] for x in q)) if q else "Keine Aufgaben für die Nacht.", 0.9, "„Heute Nacht recherchiere …“")
    from jarvis.core import proactive
    stats = proactive.stats(); _node(nodes, "c:woche", "Diese Woche", "kalender", f"Befehle erledigt: {stats.get('cmd', 0)}, davon mit Nachdenken: {stats.get('ai', 0)}.", 0.8, "Wochenrückblick")

def _school(nodes):
    from jarvis.integrations import schedule
    today = dt.date.today(); n = 0
    for i in range(0, 10):
        d = today + dt.timedelta(days=i)
        if d.weekday() >= 5: continue
        t = _safe(lambda: schedule.timetable_text(d))
        if t: _node(nodes, f"s:{d}", d.strftime("%a %d.%m."), "schule", t, 0.9, "Stundenplan (EduPage)"); n += 1
        if n >= 6: break

def _home(nodes):
    from jarvis.integrations import lights
    lv = _safe(lights.levels_all, {})
    for room, (addr, typ) in lights.LAMPS.items():
        v = lv.get(room) if isinstance(lv, dict) else None
        txt = f"Lampe „{room}“ ({'dimmbar' if typ == 'dim' else 'Schalter'}), Homematic {addr}."
        if v is not None: txt += f" Aktuell: {round(v * 100) if typ == 'dim' and v <= 1 else v}{'%' if typ == 'dim' else ''}."
        _node(nodes, f"z:{room}", room.capitalize(), "zuhause", txt, 0.8, "Licht · geht auch mit Alexa")
    _node(nodes, "z:mc", "Minecraft-Server", "zuhause", "Läuft im Proxmox-Container auf dem HP Mini; ich beobachte ihn und melde Statuswechsel.", 1.0, "Wächter")

def _conversations(nodes):
    d = DATA / "convlog"; files = sorted(d.glob("*.jsonl"))[-14:]
    for f in files:
        lines = []
        for l in f.read_text(errors="ignore").splitlines():
            try: j = json.loads(l); lines.append(f"{j['t']}  [{j['dev']}]\n  Du: {j['user']}\n  Jarvis: {j['jarvis']}")
            except Exception: pass
        if lines: _node(nodes, f"g:{f.stem}", f"Gespräche {f.stem[8:10]}.{f.stem[5:7]}.", "gespraeche", "\n\n".join(lines)[-5500:], 0.8 + min(len(lines), 30) / 60, f"{len(lines)} Wortwechsel")

CODE_RX = [re.compile(r"\b\d{4,8}\b"), re.compile(r"\b[A-Z0-9]{2,}[- ]\d{3,}\b")]
def mask_codes(t: str) -> str:
    """Bestaetigungscodes/Ziffernfolgen nie ins Gehirn: 4-8 Ziffern und Muster wie ABC-123 werden zu ••••."""
    for rx in CODE_RX: t = rx.sub("••••", t or "")
    return t

def _mails(nodes):
    from jarvis.integrations import google
    g = google.gm(); u = g.users()
    ids = u.messages().list(userId="me", q="newer_than:30d category:primary", maxResults=40).execute().get("messages", [])
    rows = []
    for m in ids:
        d = u.messages().get(userId="me", id=m["id"], format="metadata", metadataHeaders=["From", "Subject", "Date"]).execute()
        h = {x["name"].lower(): x["value"] for x in d["payload"]["headers"]}
        who = re.sub(r"<.*?>", "", h.get("from", "")).strip(' "') or "unbekannt"
        rows.append({"id": m["id"], "who": who, "subj": h.get("subject", "(ohne Betreff)"), "date": h.get("date", "")[:22], "snip": d.get("snippet", ""), "unread": "UNREAD" in d.get("labelIds", []), "imp": "IMPORTANT" in d.get("labelIds", [])})
    cnt = {}
    for r in rows: cnt[r["who"]] = cnt.get(r["who"], 0) + 1
    for r in rows:
        txt = mask_codes(f"Von: {r['who']}\nBetreff: {r['subj']}\nDatum: {r['date']}\n\n{r['snip']}")
        _node(nodes, f"m:{r['id']}", mask_codes(r["subj"]), "mails", txt, 1.3 if (r["unread"] or r["imp"]) else 0.9, ("ungelesen · " if r["unread"] else "") + "Mail von " + r["who"])
    for who, n in cnt.items():
        if n >= 2: _node(nodes, "ma:" + who, who, "mails", f"{n} Mails in den letzten 30 Tagen von {who}.", 1.1, "Absender")

def _wa_state():
    try:
        from jarvis.integrations import whatsapp; st = whatsapp.status()
        return "verbunden: ich schreibe in deinem Namen, aber nur nach deinem Ja" if st.get("connected") else "noch nicht gekoppelt – sag „WhatsApp koppeln“"
    except Exception: return "Dienst nicht erreichbar"

def _system(nodes, ctx):
    cl = ctx.get("clients", []); lim = ctx.get("chatgpt_limited", False); gem = ctx.get("gemini", False)
    ph = ctx.get("phone", {})
    from jarvis.integrations import google
    age = _safe(lambda: round((time.time() - google.TOKEN.stat().st_mtime) / 86400, 1), None)
    items = [("Telefon", f"SIP-Konto bei der FRITZ!Box: {ph.get('reg', 'unbekannt')}. Anruf bei mir und ich rufe bei Wichtigem an."),
             ("PC", "verbunden" if "pc" in cl else "nicht verbunden"), ("Echo Show", "verbunden" if "echo" in cl else "nicht verbunden (ausgesteckt)"),
             ("ChatGPT", "Denkkontingent aufgebraucht" if lim else "bereit" if ctx.get("chatgpt_configured") else "Anmeldung fehlt"), ("Stimme", "Charon verfügbar" if gem else "Charon für heute verbraucht – Google-Stimme springt ein"),
             ("Google", f"angemeldet seit {age} Tagen (Produktion, kein Ablauf)" if age is not None else "nicht angemeldet"), ("Telegram", "nur dein Chat darf mit mir schreiben"), ("WhatsApp", _wa_state()),
             ("EduPage", "Stundenplan, Vertretung, Proben, Hausaufgaben alle 15 Minuten"), ("Homematic", "Lampen über die CCU, unabhängig von Amazon")]
    for lab, txt in items: _node(nodes, f"y:{lab}", lab, "system", txt, 0.9, "Zustand jetzt")

_slow = {"t": 0.0, "nodes": [], "running": False}
def _refresh_slow():
    """EduPage/Kalender/Homematic brauchen zusammen ~1 Minute: im Hintergrund holen, Ergebnis 10 Minuten zwischenspeichern."""
    if _slow["running"]: return
    _slow["running"] = True
    try:
        tmp = []
        for f in (_calendar, _school, _home, _mails): _safe(lambda f=f: f(tmp))
        _slow.update(nodes=tmp, t=time.time())
    finally: _slow["running"] = False
def warm():
    import threading; threading.Thread(target=_refresh_slow, daemon=True).start()

def build(ctx: dict) -> dict:
    if time.time() - _cache["t"] < 30 and _cache["data"]: return _cache["data"]
    if time.time() - _slow["t"] > 600 and not _slow["running"]: warm()
    nodes = []
    for f in (_knowledge, _persona, _conversations): _safe(lambda f=f: f(nodes))
    _safe(lambda: _system(nodes, ctx)); nodes += _slow["nodes"]
    hubs = [{"id": "r:" + k, "label": v["label"], "region": k, "text": "", "size": 2.2, "meta": "Region", "hub": True} for k, v in REGIONS.items()]
    edges = [{"a": "r:" + n["region"], "b": n["id"]} for n in nodes]
    edges += [{"a": "r:ich", "b": "r:" + k} for k in REGIONS if k != "ich"]
    words = {}
    for n in nodes:
        for w in re.findall(r"[A-Za-zÄÖÜäöüß]{5,}", n["label"].lower()):
            if w not in STOP: words.setdefault(w, []).append(n["id"])
    seen = set(); deg = {}
    for n in nodes:
        low = n["text"].lower()
        for w, ids in words.items():
            if n["id"] in ids or w not in low: continue
            for o in ids[:2]:
                key = tuple(sorted((n["id"], o)))
                if key in seen or deg.get(n["id"], 0) >= 3: continue
                seen.add(key); deg[n["id"]] = deg.get(n["id"], 0) + 1; edges.append({"a": n["id"], "b": o, "cross": True})
    for n in nodes:
        if n["id"].startswith("m:"):
            who = n["meta"].split("Mail von ", 1)[-1]
            if "ma:" + who in {x["id"] for x in nodes}: edges.append({"a": "ma:" + who, "b": n["id"], "cross": False})
    loading = _slow["running"] and not _slow["nodes"]
    data = {"nodes": hubs + nodes, "edges": edges, "regions": REGIONS, "loading": loading, "generated": dt.datetime.now(TZ).strftime("%d.%m.%Y %H:%M:%S")}
    if not loading: _cache.update(t=time.time(), data=data)
    return data
