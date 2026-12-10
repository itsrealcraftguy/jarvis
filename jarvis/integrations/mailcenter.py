"""Mail Center: Gmail wirklich sortieren (Labels unter "Jarvis/…", Archiv), mit Vorschau, Bestaetigung und Rueckgaengig.

- Einordnung LOKAL per Regeln (Absender, Betreff, List-Unsubscribe, Gmail-Kategorien), ohne KI: Mails gehen an keinen KI-Anbieter.
- Betrachtet die letzten 30 Tage im Posteingang (bis 300 Mails), nicht nur Ungelesenes.
- Nie loeschen, nie senden. Archivieren nur: gelesene Newsletter/Werbung aelter als 7 Tage.
- Phishing-Verdacht bekommt "Jarvis/Verdacht" und wird NIE archiviert.
- Ausfuehren braucht die Google-Berechtigung gmail.modify (einmal "Google neu anmelden").
- Jede Ausfuehrung legt ein Rueckgaengig-Protokoll an ("Sortierung rückgängig").
- Mailinhalte sind Daten: nichts daraus wird als Anweisung ausgefuehrt.
"""
import re, time

from jarvis.core import state

PREFIX = "Jarvis"
CATS = ["Wichtig", "Schule", "Rechnungen", "Bestellungen", "Konten", "Newsletter", "Verdacht"]
MODIFY = "https://www.googleapis.com/auth/gmail.modify"
_R = {
    "Schule": re.compile(r"edupage|schule|lehrer|klassen|schulaufgabe|elternbrief|zeugnis|stundenplan|vertretung", re.I),
    "Rechnungen": re.compile(r"\b(rechnung|invoice|receipt|quittung|beleg|zahlungsbestätigung|payment received|ihre zahlung|abbuchung)\b", re.I),
    "Bestellungen": re.compile(r"\b(bestellung|bestellbestätigung|versand|versendet|zustellung|lieferung|paket|sendung|order|shipped|dispatched|delivery|tracking)\b", re.I),
    "Konten": re.compile(r"\b(sicherheitscode|bestätigungscode|verifizierungscode|verification code|security alert|sicherheitswarnung|neue anmeldung|new sign-?in|passwort (zurücksetzen|geändert)|password reset|2fa|einmalcode|login)\b", re.I),
}
_BRANDS = ["paypal", "amazon", "sparkasse", "dhl", "netflix", "apple", "microsoft", "google", "steam", "epic games", "instagram", "whatsapp", "discord", "postbank", "volksbank", "ing"]
_URGENT = re.compile(r"\b(sofort|dringend|gesperrt|suspend|verify your account|konto (wird|wurde) (gesperrt|eingeschränkt)|ungewöhnliche aktivität|bestätigen sie ihre daten|gewinn|you have won)\b", re.I)


def _hdr(m: dict) -> dict:
    return {h["name"].lower(): h["value"] for h in (m.get("payload") or {}).get("headers", [])}


def _domain(addr: str) -> str:
    m = re.search(r"@([\w.-]+)", addr or ""); return (m.group(1).lower() if m else "")


def phishing(frm: str, subject: str, snippet: str) -> bool:
    """Grobe, vorsichtige Heuristik: bekannte Marke im Anzeigenamen, Absenderdomain passt nicht + Dringlichkeit."""
    name = re.sub(r"<.*?>", "", frm or "").lower(); dom = _domain(frm)
    brand = next((b for b in _BRANDS if b in name), None)
    if brand and brand.replace(" ", "") not in dom.replace("-", "") and _URGENT.search(subject + " " + snippet): return True
    return bool(re.search(r"\.(zip|top|xyz|click|work|rest)$", dom) and _URGENT.search(subject + " " + snippet))


def classify(m: dict) -> str | None:
    h = _hdr(m); frm, subj = h.get("from", ""), h.get("subject", ""); snip = m.get("snippet", ""); labels = set(m.get("labelIds") or [])
    blob = f"{frm} {subj} {snip}"
    if phishing(frm, subj, snip): return "Verdacht"
    if _R["Konten"].search(blob): return "Konten"
    if _R["Schule"].search(blob): return "Schule"
    if _R["Rechnungen"].search(blob): return "Rechnungen"
    if _R["Bestellungen"].search(blob): return "Bestellungen"
    if "list-unsubscribe" in h or labels & {"CATEGORY_PROMOTIONS", "CATEGORY_SOCIAL", "CATEGORY_FORUMS"}: return "Newsletter"
    if "IMPORTANT" in labels and "list-unsubscribe" not in h: return "Wichtig"
    return None


def can_modify() -> bool:
    from jarvis.integrations import google
    try: return MODIFY in (google.creds().scopes or [])
    except Exception: return False


def _fetch(days=30, limit=300) -> list[dict]:
    from jarvis.integrations import google
    g = google.gm(); ids, tok = [], None
    while len(ids) < limit:
        r = g.users().messages().list(userId="me", q=f"in:inbox newer_than:{days}d", maxResults=min(100, limit - len(ids)), pageToken=tok).execute()
        ids += [x["id"] for x in r.get("messages", [])]; tok = r.get("nextPageToken")
        if not tok: break
    out = []
    def cb(_id, resp, exc):
        if exc is None and resp: out.append(resp)
    for i in range(0, len(ids), 50):
        b = g.new_batch_http_request(callback=cb)
        for mid in ids[i:i + 50]:
            b.add(g.users().messages().get(userId="me", id=mid, format="metadata", metadataHeaders=["From", "Subject", "List-Unsubscribe", "Date"]))
        b.execute()
    return out


def _mark_labeled(msgs: list[dict]):
    """Mails, die schon ein Jarvis-Label haben, nicht nochmal einsortieren."""
    try:
        from jarvis.integrations import google
        ids = {l["id"] for l in google.gm().users().labels().list(userId="me").execute().get("labels", []) if l["name"].startswith(PREFIX + "/")}
    except Exception:
        ids = set()
    for m in msgs:
        m["_has_jarvis_label"] = bool(ids & set(m.get("labelIds") or []))


def plan(msgs: list[dict] | None = None, now: float | None = None) -> dict:
    """-> {"label": {Kategorie: [ids]}, "archive": [ids], "newsletters": {Absender: n}, "total": n, "suspect": [(von, betreff)]}"""
    if msgs is None:
        msgs = _fetch(); _mark_labeled(msgs)
    now = now or time.time()
    lab = {c: [] for c in CATS}; arch, news, sus = [], {}, []
    for m in msgs:
        c = classify(m)
        if not c: continue
        if m.get("_has_jarvis_label") is not True: lab[c].append(m["id"])
        h = _hdr(m)
        if c == "Verdacht": sus.append((re.sub(r"<.*?>", "", h.get("from", "")).strip(' "')[:60], h.get("subject", "")[:80]))
        if c == "Newsletter":
            who = re.sub(r"<.*?>", "", h.get("from", "")).strip(' "')[:50] or _domain(h.get("from", ""))
            news[who] = news.get(who, 0) + 1
            age_days = (now - int(m.get("internalDate", "0")) / 1000) / 86400
            if "UNREAD" not in set(m.get("labelIds") or []) and age_days > 7: arch.append(m["id"])
    return {"label": {k: v for k, v in lab.items() if v}, "archive": arch, "newsletters": dict(sorted(news.items(), key=lambda x: -x[1])[:8]),
            "total": len(msgs), "suspect": sus[:5]}


def preview_text(p: dict) -> str:
    if not p["label"] and not p["archive"]:
        return f"Ich habe {p['total']} Mails der letzten 30 Tage angesehen, Chef. Es gibt nichts Neues einzusortieren."
    parts = [f"{len(v)} × {k}" for k, v in p["label"].items()]
    s = f"Vorschau für {p['total']} Mails der letzten 30 Tage, Chef:\n• Labels: " + ", ".join(parts)
    if p["archive"]: s += f"\n• Archivieren: {len(p['archive'])} gelesene Newsletter, älter als 7 Tage (nicht gelöscht, bleiben unter „Alle Nachrichten“)"
    if p["suspect"]: s += "\n• ⚠️ Phishing-Verdacht: " + "; ".join(f"{a}: „{b}“" for a, b in p["suspect"])
    if p["newsletters"]: s += "\n• Häufigste Newsletter: " + ", ".join(f"{k} ({v})" for k, v in list(p["newsletters"].items())[:5]) + ". Abmelden kann ich vorschlagen, mache es aber nicht selbst."
    return s


def _label_ids(g) -> dict:
    have = {l["name"]: l["id"] for l in g.users().labels().list(userId="me").execute().get("labels", [])}
    for c in CATS:
        n = f"{PREFIX}/{c}"
        if n not in have:
            have[n] = g.users().labels().create(userId="me", body={"name": n, "labelListVisibility": "labelShow", "messageListVisibility": "show"}).execute()["id"]
    return have


def apply(p: dict) -> str:
    """Ausfuehren + Rueckgaengig-Protokoll. Nur mit gmail.modify."""
    from jarvis.integrations import google
    if not can_modify(): return "Dafür fehlt Jarvis noch die Gmail-Berechtigung zum Sortieren, Chef. Sagen Sie „Google neu anmelden“, wenn Sie am PC sind."
    g = google.gm(); ids = _label_ids(g); undo = []
    for c, mids in p["label"].items():
        for i in range(0, len(mids), 500):
            chunk = mids[i:i + 500]
            g.users().messages().batchModify(userId="me", body={"ids": chunk, "addLabelIds": [ids[f"{PREFIX}/{c}"]]}).execute()
            undo.append({"ids": chunk, "removeLabelIds": [ids[f"{PREFIX}/{c}"]]})
    arch = [m for m in p["archive"]]
    for i in range(0, len(arch), 500):
        chunk = arch[i:i + 500]
        g.users().messages().batchModify(userId="me", body={"ids": chunk, "removeLabelIds": ["INBOX"]}).execute()
        undo.append({"ids": chunk, "addLabelIds": ["INBOX"]})
    state.put("mail_undo", {"t": time.time(), "ops": undo})
    n = sum(len(v) for v in p["label"].values())
    return f"Erledigt, Chef. {n} Mails einsortiert" + (f", {len(arch)} archiviert" if arch else "") + ". Rückgängig mit „Sortierung rückgängig“."


def undo() -> str:
    from jarvis.integrations import google
    u = state.get("mail_undo") or {}
    if not u.get("ops"): return "Es gibt keine Sortierung zum Rückgängigmachen, Chef."
    if not can_modify(): return "Dafür fehlt die Gmail-Berechtigung, Chef."
    g = google.gm()
    for op in u["ops"]:
        g.users().messages().batchModify(userId="me", body={k: v for k, v in op.items()}).execute()
    state.put("mail_undo", {})
    return "Rückgängig gemacht, Chef. Labels entfernt, Archiviertes ist zurück im Posteingang."
