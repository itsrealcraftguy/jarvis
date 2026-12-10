"""Lebens-Module (Idee aus „Gehirn-Module Health/Finanzen“):
- Geld: Ausgaben/Einnahmen per Satz loggen, Monatsueberblick nach Kategorien.
- Gesundheit: Schlaf, Sport, Wasser loggen, Wochenrueckblick.
- Follow-up: „sag Bescheid, wenn Max bis morgen nicht antwortet“ -> Meldung, wenn bis zur Frist nichts kam.
- Mails sortieren: ungelesene Mails in Gruppen (Codes geschwaerzt)."""
import datetime as dt, re, time, zoneinfo
from jarvis.core import state
TZ = zoneinfo.ZoneInfo("Europe/Berlin")
WD = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]

def _eur(x: float) -> str:
    s = f"{abs(x):.2f}".replace(".", ","); return (s[:-3] if s.endswith(",00") else s) + " Euro"

# ---------------- Geld ----------------
CATS = [("Essen", r"döner|pizza|burger|essen|mcdonald|mäcces|mecces|kebab|bäcker|snack|süßigkeit|getränk|trinken|eis\b|kantine|mensa|edeka|rewe|lidl|aldi|supermarkt"),
        ("Gaming", r"spiel|game|steam|playstation|psn|xbox|nintendo|v-?bucks|robux|minecraft|skin|ingame"),
        ("Freizeit", r"kino|schwimmbad|ausflug|freizeitpark|bowling|konzert|ticket|fahrkarte|bus|bahn|mvv"),
        ("Kleidung", r"schuhe|hose|shirt|pulli|jacke|klamotten|kleidung|hoodie|cap"),
        ("Technik", r"kabel|maus|tastatur|headset|handy|ladegerät|usb|ssd|technik|hülle"),
        ("Schule", r"heft|stift|schule|buch|block|taschenrechner|füller|mappe"),
        ("Geschenke", r"geschenk|geburtstag")]
def _cat(what: str) -> str:
    for n, p in CATS:
        if re.search(p, what, re.I): return n
    return "Sonstiges"
def _num(s: str) -> float: return float(s.replace(",", "."))
def _obj(s: str) -> str: return re.sub(r"^(mir|uns)\s+|^(ein|eine|einen|einem|den|die|das|neue[nms]?)\s+", "", re.sub(r"^(mir|uns)\s+", "", s.strip(" .")))

def money_parse(t: str):
    """-> ('add', betrag, was) / ('sum', monat_offset) / None"""
    m = re.search(r"(?:hab|habe|ich hab)?\s*(\d+(?:[.,]\d{1,2})?)\s*(?:€|euro|eur)\s+(?:für|fuer|bei|im|in|an)\s+(.+?)\s+(?:ausgegeben|bezahlt|gezahlt|gelassen)", t) \
        or re.search(r"(?:ausgabe|ausgegeben|bezahlt|gekauft)[:,]?\s+(\d+(?:[.,]\d{1,2})?)\s*(?:€|euro|eur)?\s+(?:für\s+)?(.+)", t)
    if m: return ("add", -_num(m.group(1)), _obj(m.group(2)))
    m = re.search(r"(?:hab|habe|ich hab)\s+(.+?)\s+für\s+(\d+(?:[.,]\d{1,2})?)\s*(?:€|euro|eur)\s+(?:gekauft|geholt|bezahlt)", t)
    if m: return ("add", -_num(m.group(2)), _obj(m.group(1)))
    m = re.search(r"(?:hab|habe|ich hab)\s+(\d+(?:[.,]\d{1,2})?)\s*(?:€|euro|eur)\s+(?:(?:von|für|vom)\s+(.+?)\s+)?(?:bekommen|gekriegt|verdient|geschenkt bekommen)", t) \
        or re.search(r"(?:einnahme|taschengeld)[:,]?\s+(\d+(?:[.,]\d{1,2})?)\s*(?:€|euro|eur)?(?:\s+(.+))?", t)
    if m: return ("add", _num(m.group(1)), (m.group(2) or "Einnahme").strip())
    if re.search(r"(wie ?viel|was) (hab|habe) ich .{0,20}(ausgegeben|verbraten)|meine ausgaben|ausgaben(übersicht)?( diesen| im| letzten)? monat|finanzen|wo(für)? ist mein geld", t):
        return ("sum", -1 if re.search(r"letzte[nm]? monat|vormonat", t) else 0)
    if re.search(r"lösch\w* (die )?letzte (ausgabe|buchung|einnahme)", t): return ("undo",)
    return None

def money(cmd) -> str:
    L = state.get("money", []) or []
    if cmd[0] == "add":
        _, amt, what = cmd; L.append({"ts": time.time(), "amt": amt, "what": what[:60], "cat": _cat(what) if amt < 0 else "Einnahme"}); state.put("money", L[-2000:])
        ms = _month_items(L, 0); out = -sum(x["amt"] for x in ms if x["amt"] < 0)
        return (f"Notiert: {_eur(amt)} für {what}." if amt < 0 else f"Notiert: plus {_eur(amt)} ({what}).") + f" Diesen Monat bisher {_eur(out)} ausgegeben."
    if cmd[0] == "undo":
        if not L: return "Da ist nichts zum Löschen."
        x = L.pop(); state.put("money", L); return f"Gelöscht: {_eur(x['amt'])} {x['what']}."
    ms = _month_items(L, cmd[1]); name = "letzten Monat" if cmd[1] else "diesen Monat"
    if not ms: return f"Für {name} hab ich noch keine Ausgaben notiert. Sagen Sie einfach „hab 5 Euro für Döner ausgegeben“."
    out = -sum(x["amt"] for x in ms if x["amt"] < 0); inc = sum(x["amt"] for x in ms if x["amt"] > 0)
    by = {}
    for x in ms:
        if x["amt"] < 0: by[x["cat"]] = by.get(x["cat"], 0) - x["amt"]
    top = sorted(by.items(), key=lambda kv: -kv[1])[:4]
    return f"{name[0].upper() + name[1:]} haben Sie {_eur(out)} ausgegeben" + (f" und {_eur(inc)} bekommen" if inc else "") + ". " + \
        ("Am meisten für " + ", ".join(f"{k} ({_eur(v)})" for k, v in top) + "." if top else "")

def _month_items(L, off):
    n = dt.datetime.now(TZ); y, m = n.year, n.month + off
    if m <= 0: y, m = y - 1, m + 12
    return [x for x in L if (d := dt.datetime.fromtimestamp(x["ts"], TZ)).year == y and d.month == m]

# ---------------- Gesundheit ----------------
def health_parse(t: str):
    m = re.search(r"(?:hab|habe|ich hab)\s+(?:nur\s+|ungefähr\s+|etwa\s+|so\s+)?(\d+(?:[.,]\d)?|halb \w+)\s*(?:stunden|std|h)\s+geschlafen", t)
    if m: return ("add", "schlaf", _num(m.group(1)) if m.group(1)[0].isdigit() else 0, "")
    m = re.search(r"(?:war|hab|habe)\s+(?:heute\s+)?(\d+)\s*(?:min|minuten|stunden?|std|h)\s+(joggen|laufen|rennen|radfahren|fahrrad|schwimmen|trainieren|training|fußball|fussball|basketball|krafttraining|gym|fitness|spazieren|wandern|tischtennis|tennis|sport|skaten|ski)", t) \
        or re.search(r"(?:war|hab|habe)\s+(?:heute\s+)?(joggen|laufen|schwimmen|im gym|trainieren|beim training|fußball|fussball|basketball|sport|radfahren|wandern|tennis)\b(?:\D+(\d+)\s*(?:min|minuten))?", t)
    if m:
        a, b = m.group(1), m.group(2)
        if a and a.isdigit():
            mins = int(a) * (60 if re.search(r"\d+\s*(stunden?|std|h)\b", m.group(0)) else 1); what = b
        else: mins = int(b) if b else 0; what = a
        return ("add", "sport", mins, what.replace("im ", "").replace("beim ", ""))
    m = re.search(r"(?:hab|habe)\s+(?:heute\s+)?(\d+(?:[.,]\d)?)\s*(?:liter|l)\s+(?:wasser\s+)?getrunken", t)
    if m: return ("add", "wasser", _num(m.group(1)), "")
    if re.search(r"(wie (war|ist|sieht).{0,15}(gesundheit|schlaf|sport|fitness)|(gesundheit|fitness|sport|schlaf)s?(-| )?(rückblick|übersicht|bilanz|statistik)|wie viel (hab|habe) ich (diese woche )?(geschlafen|sport gemacht|trainiert)|woche (beim|mit|im) (sport|schlaf|training))", t):
        return ("sum",)
    return None

def health(cmd) -> str:
    L = state.get("health", []) or []
    if cmd[0] == "add":
        _, k, v, what = cmd; L.append({"ts": time.time(), "k": k, "v": v, "what": what}); state.put("health", L[-3000:])
        if k == "schlaf":
            return f"Notiert: {str(v).replace('.', ',').removesuffix(',0')} Stunden Schlaf." + (" Ziemlich wenig, versuch heute früher ins Bett zu kommen." if v and v < 7 else " Solide.")
        if k == "sport":
            wk = sum(x["v"] for x in _week(L) if x["k"] == "sport")
            return f"Stark, {what}{f' {v} Minuten' if v else ''} notiert. Diese Woche {wk} Minuten Sport." if True else ""
        return f"Notiert: {str(v).replace('.', ',')} Liter."
    W = _week(L)
    if not W: return "Diese Woche hab ich noch nichts notiert. Sagen Sie z. B. „hab 8 Stunden geschlafen“ oder „war 30 Minuten joggen“."
    sl = [x["v"] for x in W if x["k"] == "schlaf" and x["v"]]; sp = [x for x in W if x["k"] == "sport"]
    p = []
    if sl: p.append(f"im Schnitt {str(round(sum(sl) / len(sl), 1)).replace('.', ',')} Stunden geschlafen ({len(sl)} {'Nacht' if len(sl) == 1 else 'Nächte'} notiert)")
    if sp: p.append(f"{len(sp)}-mal Sport, zusammen {sum(x['v'] for x in sp)} Minuten ({', '.join(sorted({x['what'] for x in sp if x['what']}))})")
    wa = [x["v"] for x in W if x["k"] == "wasser"]
    if wa: p.append(f"im Schnitt {str(round(sum(wa) / len(wa), 1)).replace('.', ',')} Liter getrunken")
    return "Diese Woche haben Sie " + " und ".join(p) + "."

def _week(L): return [x for x in L if x["ts"] > time.time() - 7 * 86400]

# ---------------- Follow-up ----------------
def followup_parse(t: str):
    m = re.search(r"(?:sag|gib)\w*\s+(?:mir\s+)?bescheid,?\s+(?:wenn|falls)\s+(.+?)\s+(?:mir\s+)?(?:bis\s+(.+?)\s+)?(?:nicht|immer noch nicht|noch nicht)\s+(?:geantwortet hat|antwortet|zurückschreibt|zurückgeschrieben hat|schreibt|geschrieben hat|reagiert)", t) \
        or re.search(r"erinner\w*\s+mich,?\s+(?:wenn|falls)\s+(.+?)\s+(?:mir\s+)?(?:bis\s+(.+?)\s+)?(?:nicht|immer noch nicht|noch nicht)\s+(?:geantwortet hat|antwortet|zurückschreibt|zurückgeschrieben hat|schreibt|reagiert)", t)
    if m: return ("add", m.group(1).strip(), (m.group(2) or "").strip())
    if re.search(r"(auf wen|auf welche antworten) warte ich|offene follow.?ups|wer muss mir noch antworten", t): return ("list",)
    return None

def _deadline(s: str) -> dt.datetime:
    n = dt.datetime.now(TZ); s = s.lower()
    if not s: return n + dt.timedelta(hours=24)
    m = re.search(r"in (\d+) (stunden?|minuten?)", s)
    if m: return n + (dt.timedelta(hours=int(m.group(1))) if m.group(2).startswith("st") else dt.timedelta(minutes=int(m.group(1))))
    day = n.date()
    try:
        from jarvis.integrations import schedule
        d = schedule.parse_date(s)
        if d: day = d
    except Exception: pass
    hm = re.search(r"(\d{1,2})(?:[:.](\d{2}))?\s*uhr", s)
    if hm: h, mi = int(hm.group(1)), int(hm.group(2) or 0)
    elif "abend" in s: h, mi = 20, 0
    elif "mittag" in s: h, mi = 13, 0
    elif "früh" in s or "morgen früh" in s: h, mi = 9, 0
    else: h, mi = 18, 0
    out = dt.datetime.combine(day, dt.time(h, mi), TZ)
    return out if out > n else out + dt.timedelta(days=1)

def followup(cmd) -> str:
    L = state.get("followups", []) or []
    if cmd[0] == "add":
        who = re.sub(r"^(der|die|das)\s+", "", cmd[1]).strip(); dl = _deadline(cmd[2]); jid = ""
        try:
            from jarvis.integrations import whatsapp
            r = whatsapp.resolve_name(who)
            if isinstance(r, (tuple, list)) and r: who, jid = r[0], (r[1] if len(r) > 1 else "")
            elif isinstance(r, str) and r: who = r
        except Exception: pass
        L.append({"who": who, "jid": jid, "deadline": dl.timestamp(), "since": time.time()}); state.put("followups", L)
        when = "morgen" if dl.date() == dt.date.today() + dt.timedelta(days=1) else "heute" if dl.date() == dt.date.today() else WD[dl.weekday()]
        return f"Alles klar. Wenn {who} bis {when} {dl:%H:%M} Uhr nicht antwortet, sage ich Ihnen Bescheid."
    if not L: return "Sie warten gerade auf niemanden."
    return "Sie warten auf: " + ", ".join(f"{x['who']} (bis {dt.datetime.fromtimestamp(x['deadline'], TZ):%d.%m. %H:%M})" for x in L) + "."

def _match(name: str, who: str) -> bool:
    a, b = name.lower(), who.lower()
    return bool(a and b) and (b in a or a.split()[0] == b.split()[0])

def on_message(item: dict):
    """Neue Nachricht an den Chef: erledigte Follow-ups entfernen."""
    L = state.get("followups", []) or []
    if not L: return
    nm = item.get("name") or ""; keep = []
    for x in L:
        same = x.get("jid") and (item.get("from") == x["jid"] or item.get("chat") == x["jid"])
        if not item.get("group") and (same or _match(nm, x["who"])):
            from jarvis.core import notify
            try: notify.text(f"✅ {x['who']} hat geantwortet: „{(item.get('text') or '')[:120]}“")
            except Exception: pass
        else: keep.append(x)
    state.put("followups", keep)

def followup_job():
    from jarvis.core import actions, notify
    L = state.get("followups", []) or []; keep = []
    for x in L:
        if time.time() >= x["deadline"]:
            if not actions.halted():
                try: notify.text(f"⏰ {x['who']} hat Ihnen immer noch nicht geantwortet. Wollen Sie nachhaken? Sagen Sie z. B. „Schreib {x['who'].split()[0]}: …“")
                except Exception: pass
        else: keep.append(x)
    state.put("followups", keep)

# ---------------- Mails sortieren ----------------
def mail_prompt():
    """-> (fertiger_text, None) wenn nichts da, sonst (None, prompt). Codes werden geschwaerzt."""
    from jarvis.integrations import google
    g = google.gm(); ids = g.users().messages().list(userId="me", q="is:unread newer_than:3d -category:promotions -category:social", maxResults=25).execute().get("messages", [])
    if not ids: return "Keine ungelesenen Mails der letzten drei Tage. Postfach ist sauber.", None
    rows = []
    for m in ids:
        d = g.users().messages().get(userId="me", id=m["id"], format="metadata", metadataHeaders=["From", "Subject"]).execute()
        h = {x["name"]: x["value"] for x in d["payload"]["headers"]}
        frm = re.sub(r"<.*?>", "", h.get("From", "")).strip(' "')
        rows.append(re.sub(r"\b[A-Z0-9]{0,3}-?\d{4,8}\b", "••••", f"{frm} | {h.get('Subject', '')} | {d.get('snippet', '')[:140]}"))
    return None, ("Sortiere diese " + str(len(rows)) + " ungelesenen Mails eines 15-jährigen Schülers in Gruppen: „Musst du antworten oder handeln“, „Schule“, „Konten und Codes“, „Bestellungen und Lieferungen“, „Info und Newsletter“. "
                  "Lass leere Gruppen weg. Pro Gruppe eine Zeile: Gruppenname, Doppelpunkt, die Mails ganz knapp (Absender und worum es geht). Beginne mit einem kurzen Satz, wie viele es sind und was am wichtigsten ist. Keine Codes nennen, kein Markdown.\n\n" + "\n".join(rows))
