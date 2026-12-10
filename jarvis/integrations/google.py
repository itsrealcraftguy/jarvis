"""Google Kalender + Gmail (OAuth-Token aus /var/lib/jarvis/secrets). Loeschen/Senden nur ueber confirm."""
import base64, datetime as dt, json, re, zoneinfo
from email.mime.text import MIMEText
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from jarvis.core.config import DATA
TZ = zoneinfo.ZoneInfo("Europe/Berlin"); TOKEN = DATA / "secrets" / "google_token.json"
_c = None
def creds():
    global _c
    if _c is None:
        t = json.loads(TOKEN.read_text())
        _c = Credentials(t["token"], refresh_token=t["refresh_token"], token_uri=t["token_uri"], client_id=t["client_id"], client_secret=t["client_secret"], scopes=t["scopes"])
    if not _c.valid: _c.refresh(Request())
    return _c
import threading as _th
_tl = _th.local()
def cal():
    """Kalender-Dienst je Thread wiederverwenden (httplib2 ist nicht threadsicher; Neuaufbau kostet Zeit)."""
    c = creds()
    if getattr(_tl, "cal", None) is None or getattr(_tl, "cred", None) is not c: _tl.cal = build("calendar", "v3", credentials=c, cache_discovery=False); _tl.cred = c
    return _tl.cal
def _changed():
    try:
        from jarvis.integrations import schedule; schedule.gcal_clear()
    except Exception: pass
def gm(): return build("gmail", "v1", credentials=creds(), cache_discovery=False)

# ---- Kalender
def events(start: dt.datetime, end: dt.datetime) -> list[dict]:
    r = cal().events().list(calendarId="primary", timeMin=start.isoformat(), timeMax=end.isoformat(), singleEvents=True, orderBy="startTime", maxResults=25).execute()
    out = []
    for e in r.get("items", []):
        s = e["start"].get("dateTime") or e["start"].get("date")
        out.append({"id": e["id"], "title": e.get("summary", "(ohne Titel)"), "start": s, "allday": "dateTime" not in e["start"], "color": e.get("colorId", ""), "location": e.get("location", "")})
    return out
def day_events(day: dt.date) -> list[dict]:
    a = dt.datetime.combine(day, dt.time.min, TZ); return events(a, a + dt.timedelta(days=1))
def speak_events(evs: list[dict]) -> str:
    if not evs: return "nichts"
    parts = []
    for e in evs[:6]:
        if e["allday"]: parts.append(f"ganztägig {e['title']}")
        else: d = dt.datetime.fromisoformat(e["start"]); parts.append(f"{d.hour} Uhr{' ' + str(d.minute) if d.minute else ''} {e['title']}")
    return ", ".join(parts)
def create_event(title: str, start: dt.datetime, minutes=60) -> str:
    cal().events().insert(calendarId="primary", body={"summary": title, "start": {"dateTime": start.isoformat(), "timeZone": "Europe/Berlin"}, "end": {"dateTime": (start + dt.timedelta(minutes=minutes)).isoformat(), "timeZone": "Europe/Berlin"}}).execute()
    _changed(); return f"Eingetragen, Chef: {title}."
def create_allday(title: str, day: dt.date) -> str:
    cal().events().insert(calendarId="primary", body={"summary": title, "start": {"date": day.isoformat()}, "end": {"date": (day + dt.timedelta(days=1)).isoformat()}}).execute()
    _changed(); return f"Eingetragen, Chef: {title}."
_EV_STOP = {"den", "die", "das", "der", "dem", "termin", "termine", "kalender", "bitte", "mal", "um", "uhr", "am", "beim", "bei", "mit",
            "von", "vom", "zum", "zur", "mein", "meinen", "meine", "ähm", "äh", "ab", "weg", "raus", "aus", "dem", "heute", "morgen",
            "übermorgen", "streichen", "löschen", "lösche", "entfernen", "absagen", "jetzt", "doch", "einfach", "eintrag", "the"}
def _ev_norm(s: str) -> str:
    s = s.lower(); s = re.sub(r"\b(doktor|doctor|dr)\b\.?", "dr", s); return s

def match_events(query: str, evs: list[dict], today: dt.date | None = None) -> list[dict]:
    """Termine zu einer losen Beschreibung finden: Woerter im Titel (unscharf), Uhrzeit, heute/morgen/uebermorgen."""
    import difflib
    q = _ev_norm(query or ""); today = today or dt.datetime.now(TZ).date()
    mh = re.search(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*uhr\b|\bum\s+(\d{1,2})(?:[:.](\d{2}))?\b", q)
    hour = int(mh.group(1) or mh.group(3)) if mh else None
    day = today if re.search(r"\bheute\b", q) else today + dt.timedelta(days=1) if re.search(r"\bmorgen\b", q) and not re.search(r"übermorgen", q) else today + dt.timedelta(days=2) if re.search(r"übermorgen", q) else None
    words = [w for w in re.findall(r"[a-zäöüß0-9]+", re.sub(r"\b\d{1,2}([:.]\d{2})?\s*uhr\b", " ", q)) if w not in _EV_STOP and not w.isdigit() and len(w) >= 2]
    if not words and hour is None and day is None: return []
    out = []
    for e in evs:
        try: st = dt.datetime.fromisoformat(e["start"]) if not e.get("allday") else None; d = st.date() if st else dt.date.fromisoformat(e["start"][:10])
        except Exception: continue
        if day and d != day: continue
        if hour is not None and (not st or st.hour != hour): continue
        tw = re.findall(r"[a-zäöüß0-9]+", _ev_norm(e["title"]))
        hit = sum(1 for w in words if any(w == x or (len(w) >= 4 and (w in x or difflib.SequenceMatcher(None, w, x).ratio() >= 0.8)) for x in tw))
        if words and not hit and not (hour is not None or day): continue
        if words and not hit and len(words) > 1: continue
        out.append((hit * 3 + (2 if hour is not None else 0) + (1 if day else 0), e))
    out.sort(key=lambda x: -x[0])
    return [e for _, e in out]

def find_event(query: str) -> dict | None:
    now = dt.datetime.now(TZ); r = events(now, now + dt.timedelta(days=60))
    hits = match_events(query, r)
    return hits[0] if hits else None

def upcoming_events(days: int = 3) -> list[dict]:
    now = dt.datetime.now(TZ); return events(now, now + dt.timedelta(days=days))
def delete_event(eid: str) -> str:
    cal().events().delete(calendarId="primary", eventId=eid).execute(); _changed(); return "Gelöscht, Chef."

# ---- Gmail
def unread_overview(max_n=8) -> list[dict]:
    g = gm(); ids = g.users().messages().list(userId="me", q="is:unread newer_than:1d category:primary", maxResults=max_n).execute().get("messages", [])
    out = []
    for m in ids:
        d = g.users().messages().get(userId="me", id=m["id"], format="metadata", metadataHeaders=["From", "Subject"]).execute()
        h = {x["name"]: x["value"] for x in d["payload"]["headers"]}
        out.append({"from": re.sub(r"<.*?>", "", h.get("From", "")).strip(' "'), "subject": h.get("Subject", ""), "snippet": d.get("snippet", "")[:120]})
    return out
def find_code(sender_hint: str) -> str | None:
    """Neueste Mail der letzten 30 Min vom Absender -> Code. Wird nie geloggt/gespeichert."""
    g = gm(); r = g.users().messages().list(userId="me", q=f"newer_than:1h {sender_hint}", maxResults=3).execute().get("messages", [])
    for m in r:
        d = g.users().messages().get(userId="me", id=m["id"], format="full").execute()
        body = d.get("snippet", "")
        for part in [d["payload"]] + d["payload"].get("parts", []):
            data = part.get("body", {}).get("data")
            if data: body += " " + base64.urlsafe_b64decode(data).decode("utf-8", "ignore")
        mt = re.search(r"(?:code|Code|Bestätigungscode|verification)[^0-9A-Za-z]{0,40}([0-9]{4,8})", body) or re.search(r"\b([0-9]{6})\b", body)
        if mt: return mt.group(1)
    return None
CODE_KW = re.compile(r"(code|bestätigung|verifizier|verification|einmal|anmelde|login|sign.?in|passcode|otp|tan\b|pin\b|sicherheits)", re.I)
def latest_code(hint: str = "", hours: int = 2):
    """Neueste Mail mit Bestaetigungscode (optional von 'hint') -> (absender, code, minuten_alt) oder None. Wird nie geloggt/gespeichert."""
    import email.utils, time as _t
    g = gm(); q = f"newer_than:{hours}h" + (f" {hint}" if hint else "")
    for m in g.users().messages().list(userId="me", q=q, maxResults=10).execute().get("messages", []):
        d = g.users().messages().get(userId="me", id=m["id"], format="full").execute()
        subj = _hdr(d, "Subject"); body = subj + " " + d.get("snippet", "")
        parts = [d["payload"]] + d["payload"].get("parts", []) + [pp for p in d["payload"].get("parts", []) for pp in p.get("parts", [])]
        for part in parts:
            data = part.get("body", {}).get("data")
            if data and part.get("mimeType", "").startswith("text/"): body += " " + re.sub(r"<[^>]+>", " ", base64.urlsafe_b64decode(data).decode("utf-8", "ignore"))
        if not CODE_KW.search(body): continue
        mt = (re.search(r"(?:code|Code|CODE|Bestätigungscode|verification|Einmal\w*|PIN|TAN|OTP)[^0-9A-Za-z]{0,60}?\b(\d{3}[ -]?\d{3}|\d{4,8}|[A-Z0-9]{3}-[A-Z0-9]{3,4})\b", body)
              or re.search(r"\b(\d{3}[ -]\d{3})\b", body) or re.search(r"(?<![\d.,:/])\b(\d{6})\b(?![\d.,:/])", body))
        if not mt: continue
        who = re.sub(r"<.*?>", "", _hdr(d, "From")).strip(' "') or "unbekannt"
        try: age = int((_t.time() - int(d.get("internalDate", "0")) / 1000) / 60)
        except Exception: age = 0
        return who, mt.group(1).replace(" ", ""), age
    return None
def draft(to: str, subject: str, body: str) -> str:
    m = MIMEText(body); m["to"] = to; m["subject"] = subject
    d = gm().users().drafts().create(userId="me", body={"message": {"raw": base64.urlsafe_b64encode(m.as_bytes()).decode()}}).execute(); return d["id"]
def find_draft(query: str = "") -> dict | None:
    """Passenden Gmail-Entwurf finden (Betreff/Empfaenger enthaelt query; sonst der neueste). -> {id, subject, to}"""
    L = gm().users().drafts().list(userId="me", maxResults=15).execute().get("drafts", [])
    q = re.sub(r"\b(die|den|der|meine?n?|mail|e-?mail|entwurf|entwürfe|test-?mail)\b", " ", (query or "").lower()).strip()
    best = None
    for d in L:
        m = gm().users().drafts().get(userId="me", id=d["id"], format="metadata").execute()["message"]
        h = {x["name"].lower(): x["value"] for x in m.get("payload", {}).get("headers", [])}
        item = {"id": d["id"], "subject": h.get("subject", "(ohne Betreff)"), "to": h.get("to", "")}
        if best is None: best = item                                   # neuester Entwurf als Rueckfall
        if not q or q in item["subject"].lower() or q in item["to"].lower() or ("test" in (query or "").lower() and "test" in item["subject"].lower()): return item
    return best if not q else None
def send_draft(draft_id: str) -> str:
    gm().users().drafts().send(userId="me", body={"id": draft_id}).execute(); return "Gesendet, Chef."

def _hdr(d, name): return next((h["value"] for h in d["payload"]["headers"] if h["name"].lower() == name.lower()), "")
def _body_text(d) -> str:
    out = d.get("snippet", "")
    def walk(part):
        nonlocal out
        if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"): out = base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", "ignore")
        for q in part.get("parts", []) or []: walk(q)
    walk(d["payload"]); return out
def find_message(who: str) -> dict | None:
    """Neueste Mail von/an 'who' (Name oder Adresse)."""
    g = gm(); r = g.users().messages().list(userId="me", q=f"from:{who} OR {who}", maxResults=1).execute().get("messages", [])
    if not r: return None
    d = g.users().messages().get(userId="me", id=r[0]["id"], format="full").execute()
    return {"id": d["id"], "thread": d["threadId"], "from": _hdr(d, "From"), "subject": _hdr(d, "Subject"), "msgid": _hdr(d, "Message-ID"), "text": _body_text(d)[:4000]}
def reply_draft(m: dict, body: str) -> str:
    to = re.search(r"<([^>]+)>", m["from"]); to = to.group(1) if to else m["from"]
    msg = MIMEText(body); msg["to"] = to; msg["subject"] = m["subject"] if m["subject"].lower().startswith("re:") else "Re: " + m["subject"]
    if m.get("msgid"): msg["In-Reply-To"] = m["msgid"]; msg["References"] = m["msgid"]
    d = gm().users().drafts().create(userId="me", body={"message": {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode(), "threadId": m["thread"]}}).execute()
    return d["id"]
