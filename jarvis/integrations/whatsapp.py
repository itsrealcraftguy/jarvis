"""WhatsApp ueber den lokalen Dienst jarvis-whatsapp (Baileys, verknuepftes Geraet).
Senden NUR nach Bestaetigung des Chefs (confirm) - nie automatisch."""
import os, re, time, datetime as dt, zoneinfo, logging, httpx
U = "http://127.0.0.1:8082"; TZ = zoneinfo.ZoneInfo("Europe/Berlin"); log = logging.getLogger("jarvis.whatsapp")
OWNER_NAME = os.environ.get("OWNER_NAME", "Alex")   # Name des Besitzers fuer Sprachnachrichten an andere
def _h(): return {"Authorization": "Bearer " + os.environ.get("INTERNAL_TOKEN", "")}
def status() -> dict:
    try: return httpx.get(U + "/status", headers=_h(), timeout=5).json()
    except Exception: return {"connected": False, "down": True}
def pair(phone: str) -> dict: return httpx.post(U + "/pair", json={"phone": phone}, headers=_h(), timeout=40).json()
def contacts(q: str) -> list: return httpx.get(U + "/contacts", params={"q": q}, headers=_h(), timeout=5).json()
def _log_sent(to: str, text: str):
    """Gesendete Nachrichten 3 Tage merken (z. B. damit Jarvis nach dem Gratulieren nicht nochmal fragt)."""
    try:
        from jarvis.core import state
        L = [x for x in state.get("wa_sent", []) if time.time() - x.get("t", 0) < 3 * 86400]; L.append({"t": time.time(), "to": to, "text": text[:300]}); state.put("wa_sent", L[-60:])
    except Exception as e: log.warning("wa_sent: %s", str(e)[:80])
def _name_of(to: str) -> str:
    try:
        import json; c = json.load(open("/var/lib/jarvis/whatsapp-auth/contacts.json")).get(to, {})
        return c.get("name") or c.get("notify") or to
    except Exception: return to
def already_greeted(name: str, d: dt.date) -> bool:
    """Schon gratuliert (seit dem Vortag gesendet) oder Gratulation eingeplant?"""
    n = name.lower().split()[0]; since = dt.datetime.combine(d - dt.timedelta(days=1), dt.time.min, TZ).timestamp()
    def hit(to, text): return "geburt" in text.lower() and (n in _name_of(to).lower() or n in text.lower() or n in str(to).lower())
    try:
        from jarvis.core import state
        if any(x.get("t", 0) >= since and hit(x.get("to", ""), x.get("text", "")) for x in state.get("wa_sent", [])): return True
    except Exception: pass
    try:                                       # selbst vom Handy gratuliert? (Gruss-Woerter im Chat mit der Person)
        GR = re.compile(r"geburt|alles gute|happy birthday|\bhbd\b|\bhappy bday|🎂|🥳|🎉|herzlichen glückwunsch", re.I)
        for x in httpx.get(U + "/mine", params={"since": int(since)}, headers=_h(), timeout=4).json():
            if not x["chat"].endswith("@g.us") and n in (x.get("name") or "").lower() and GR.search(x.get("text", "")): return True
    except Exception: pass
    try:
        from jarvis.core import scheduler
        for j in scheduler.sched.get_jobs():
            if j.func is send_job and hit(j.args[0], j.args[1]): return True
    except Exception: pass
    return False
def send(to: str, text: str) -> str:
    r = httpx.post(U + "/send", json={"to": to, "text": text}, headers=_h(), timeout=40); j = r.json()
    if r.status_code == 200:
        try:
            from jarvis.core import flows; flows.emit("r:ich", "y:WhatsApp", f"An {to}: {text}", "out")
        except Exception: pass
        _log_sent(to, text)
        return "Gesendet, Chef."
    if r.status_code == 503: return "WhatsApp ist gerade nicht verbunden, Chef. Sagen Sie „WhatsApp koppeln“."
    if r.status_code == 409: return "Da gibt es mehrere: " + ", ".join(o.get("name") or o.get("notify") or o["id"] for o in j.get("options", [])) + ". Wen meinen Sie, Chef?"
    if r.status_code == 404: return "Den Kontakt finde ich in WhatsApp nicht, Chef. Sag mir die Nummer."
    return "Das Senden hat nicht geklappt, Chef."
def send_job(to: str, text: str):
    """Fuer geplante Nachrichten (Scheduler): Ergebnis per Telegram melden."""
    res = send(to, text)
    try:
        from jarvis.core import notify; notify.text(("✅ " if res.startswith("Gesendet") else "⚠️ ") + f"WhatsApp an {to}: {res}")
    except Exception: pass
def _label(c: dict) -> str: return c.get("name") or c.get("notify") or "?"
def _clean(m: list) -> list:
    """Kanaele/Broadcasts raus (dahin kann man nicht schreiben); interne LID-Doppel raus, wenn dieselbe Person mit Nummer da ist."""
    m = [c for c in m if not str(c.get("id", "")).endswith(("@newsletter", "@broadcast"))]
    pn = {_label(c).lower() for c in m if str(c.get("id", "")).endswith("@s.whatsapp.net")}
    return [c for c in m if not (str(c.get("id", "")).endswith("@lid") and _label(c).lower() in pn)]
def resolve_name(name: str):
    """-> (anzeige, ziel) oder (None, fehlertext). ziel = JID oder Nummer. Bei einer Nummer wird der Kontaktname gesucht."""
    st = status()
    if re.search(r"\d{6,}", name):
        num = re.sub(r"[^\d+]", "", name); d = re.sub(r"\D", "", num); d = ("49" + d[1:]) if d.startswith("0") and not d.startswith("00") else d.lstrip("0")
        if st.get("connected"):
            try:
                hit = [c for c in contacts(d[-9:]) if d[-9:] in re.sub(r"\D", "", str(c.get("id", "")) + str(c.get("phone", "")))]
                hit = [c for c in _clean(hit) if str(c.get("id", "")).endswith("@s.whatsapp.net")]
                if hit: return _label(hit[0]), hit[0]["id"]
            except Exception: pass
        return num, num
    if not st.get("connected"): return name, name                 # noch nicht gekoppelt: Name merken, beim Senden aufloesen
    m = _clean(contacts(name))
    if len(m) == 1: return _label(m[0]), m[0]["id"]
    if len(m) > 1:
        exact = [c for c in m if _label(c).lower() == name.lower()]
        if len(exact) == 1: return _label(exact[0]), exact[0]["id"]
        persons = [c for c in (exact or m) if str(c.get("id", "")).endswith("@s.whatsapp.net")]
        if len(persons) == 1: return _label(persons[0]), persons[0]["id"]
        return None, "Da gibt's mehrere: " + ", ".join(_label(c) for c in m[:5]) + ". Welchen meinen Sie, Chef?"
    return name, name
def propose(name: str, text: str, when: dt.datetime | None = None) -> str:
    """Nachricht vorschlagen; der Chef bestaetigt mit Ja (60 Min gueltig)."""
    from jarvis.core import confirm, scheduler
    shown, target = resolve_name(name)
    if shown is None: return target
    if when:
        def fn():
            scheduler.sched.add_job(send_job, "date", run_date=when, args=[target, text])
            return f"Alles klar, Chef. Ich schreibe {shown} {'morgen' if when.date() > dt.date.today() else 'heute'} um {when.strftime('%H:%M')} auf WhatsApp."
        return confirm.request(f"Soll ich {shown} {'morgen' if when.date() > dt.date.today() else 'heute'} um {when.strftime('%H:%M')} auf WhatsApp schreiben: „{text}“?", fn, ttl=6 * 3600, meta={"kind": "wa", "name": name, "when": when}).replace(" Soll ich das tun, Chef?", "")
    return confirm.request(f"Soll ich {shown} auf WhatsApp schreiben: „{text}“?", lambda: send(target, text), ttl=3600, meta={"kind": "wa", "name": name, "when": None}).replace(" Soll ich das tun, Chef?", "")
EDIT = re.compile(r"^(?:nein[,.!]?\s*)?(?:(?:schreib|schick|sag)\w*\s+(?:ihm\s+|ihr\s+)?)?(?:lieber|stattdessen|besser|eher)\s*[:,]?\s*(.+)$", re.I | re.S)
def edit_pending(raw: str):
    """'schreib lieber X' auf einen offenen WhatsApp-Vorschlag: mit dem neuen Text ausfuehren (der Chef hat Empfaenger und Text selbst festgelegt)."""
    from jarvis.core import confirm
    p = confirm._pending; meta = p.get("meta") or {}
    if meta.get("kind") != "wa" or not (p.get("fn") or meta.get("edit_only")) or time.time() > p.get("until", 0): return None
    m = EDIT.match(raw.strip())
    if not m: return None
    text = m.group(1).strip().strip("„“\"")
    shown, target = resolve_name(meta["name"])
    if shown is None: return target
    p["fn"] = None; p["meta"] = None; when = meta.get("when")
    if meta.get("voice"): return propose_voice(meta["name"], text)
    if when:
        from jarvis.core import scheduler
        scheduler.sched.add_job(send_job, "date", run_date=when, args=[target, text])
        return f"Alles klar, Chef. Ich schreibe {shown} {'morgen' if when.date() > dt.date.today() else 'heute'} um {when.strftime('%H:%M')}: „{text}“"
    return send(target, text)

BDAY = re.compile(r"(geburtstag|geb\.|bday|birthday)", re.I)
def birthdays(days: int = 1):
    """Geburtstage heute/morgen aus dem Kalender: [(datum, name)]"""
    from jarvis.integrations import schedule
    out = []
    for d, n, t in schedule._gcal_events(dt.date.today(), dt.date.today() + dt.timedelta(days=days), skip_holidays=True):
        if BDAY.search(n):
            name = re.sub(r"(?i)\b(geburtstag|geb\.?|bday|birthday|hat|von|'s|s)\b", " ", n).strip(" -:'")
            name = re.sub(r"\s+", " ", name).strip()
            if name: out.append((d, name))
    return out
def birthday_text(name: str) -> str: return f"Alles Gute zum Geburtstag, {name}! 🎉 Lass dich heute richtig feiern!"
def propose_birthday(d: dt.date, name: str) -> str:
    when = None if d == dt.date.today() else dt.datetime.combine(d, dt.time(9, 0), TZ)
    return propose(name, birthday_text(name), when)

JARVIS_INTRO = f"Hier ist Jarvis, der Assistent von {OWNER_NAME}."
def third_person(text: str) -> str:
    """'dass ich spaeter komme' -> 'Alex kommt später.' (Jarvis spricht ueber den Besitzer, nicht als er)."""
    t = text.strip()
    if not re.match(r"(?i)^(dass|das)\s+", t) and not re.search(r"(?i)\b(ich|mir|mich|mein\w*)\b", t): return t
    import asyncio
    from jarvis.brain import codex_bridge
    try:
        out, _ = asyncio.run(codex_bridge.ask(f"Formuliere diese Nachricht als einen kurzen gesprochenen Satz, den Jarvis im Auftrag von {OWNER_NAME} ausrichtet. Sprich über {OWNER_NAME} in der dritten Person ({OWNER_NAME} …), locker und freundlich. Füge NICHTS hinzu, was nicht in der Nachricht steht. Ohne Anrede, ohne Anführungszeichen, nur der Satz: " + t, context="", effort="low"))
        return out.strip().strip('"„“') or t
    except Exception: return t
def make_voice(text: str, intro: bool = True):
    """Text -> (ogg_bytes, sekunden, wellenform[64]). Immer mit kurzer Ansage, dass Jarvis spricht. Stimme: Charon wenn verfuegbar, sonst Google."""
    import asyncio, subprocess, numpy as np
    from jarvis.voice import tts
    if intro: text = third_person(text)
    full = f"{JARVIS_INTRO} {text.strip()}" if intro else text.strip()
    pcm = b""
    from jarvis.voice import eleven
    if eleven.active(full):                                    # Jarvis Konrad (ElevenLabs) in voller Qualitaet
        try:
            mp = eleven.mp3(full)
            pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ar", "24000", "-ac", "1", "pipe:1"], input=mp, capture_output=True).stdout
            if pcm:
                a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32); sec = len(a) / 24000
                chunks = np.array_split(np.abs(a), 64); rms = np.array([float(np.sqrt(np.mean(c ** 2))) if len(c) else 0.0 for c in chunks]); wave = (rms / (rms.max() or 1) * 100).astype(int).tolist()
                ogg = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-ar", "48000", "-c:a", "libopus", "-b:a", "64k", "-f", "ogg", "pipe:1"], input=mp, capture_output=True).stdout
                if ogg: return ogg, sec, wave, full
        except Exception as e: log.warning("ElevenLabs Sprachnachricht: %s", str(e)[:80])
        pcm = b""
    if tts.gemini_available():
        try: pcm = tts.polish(tts._gemini(tts.prep(full), 60))
        except Exception: pcm = b""
    if not pcm:
        async def _g(): return b"".join([c async for c in tts.google_stream(full)])
        pcm = asyncio.run(_g())
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32); sec = len(a) / 24000
    chunks = np.array_split(np.abs(a), 64); rms = np.array([float(np.sqrt(np.mean(c ** 2))) if len(c) else 0.0 for c in chunks]); wave = (rms / (rms.max() or 1) * 100).astype(int).tolist()
    ogg = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "pipe:0", "-ar", "48000", "-c:a", "libopus", "-b:a", "32k", "-application", "voip", "-f", "ogg", "pipe:1"], input=pcm, capture_output=True, check=True).stdout
    return ogg, sec, wave, full
def send_voice(to: str, ogg: bytes, sec: float, wave: list, label: str) -> str:
    import base64
    r = httpx.post(U + "/send", json={"to": to, "audio_b64": base64.b64encode(ogg).decode(), "seconds": sec, "waveform": wave}, headers=_h(), timeout=60)
    if r.status_code == 200:
        try:
            from jarvis.core import flows; flows.emit("r:ich", "y:WhatsApp", f"Sprachnachricht an {to}: {label}", "out")
        except Exception: pass
        return "Sprachnachricht gesendet, Chef."
    return {503: "WhatsApp ist gerade nicht verbunden, Chef.", 404: "Den Kontakt finde ich in WhatsApp nicht, Chef.", 409: "Da gibt es mehrere mit dem Namen, Chef. Wen genau?"}.get(r.status_code, "Das Senden hat nicht geklappt, Chef.")
def propose_voice(name: str, text: str) -> str:
    """Sprachnachricht vorschlagen: Vorschau kommt per Telegram, gesendet wird erst nach Ja."""
    import tempfile, os as _os
    from jarvis.core import confirm, notify
    shown, target = resolve_name(name)
    if shown is None: return target
    ogg, sec, wave, full = make_voice(text)
    p = tempfile.mktemp(suffix=".ogg"); open(p, "wb").write(ogg)
    try: notify.voice(p, caption=f"Vorschau: Sprachnachricht an {shown} ({sec:.0f} s)")
    finally: _os.remove(p)
    return confirm.request(f"Soll ich {shown} diese Sprachnachricht schicken: „{full}“? Die Vorschau zum Anhören habe ich Ihnen gerade geschickt.", lambda: send_voice(target, ogg, sec, wave, text), ttl=3600, meta={"kind": "wa", "name": name, "when": None, "voice": True}).replace(" Soll ich das tun, Chef?", "")

# ---- Jarvis' eigenes WhatsApp-Konto (Bot): Chat mit dem Chef ----
BOT = "http://127.0.0.1:8083"
def owner() -> str:
    d = re.sub(r"\D", "", os.environ.get("OWNER_MOBILE", "").split(",")[0])
    return ("49" + d[1:]) if d.startswith("0") and not d.startswith("00") else d.lstrip("0")
def bot_status() -> dict:
    try: return httpx.get(BOT + "/status", headers=_h(), timeout=4).json()
    except Exception: return {"connected": False, "down": True}
def bot_pair(phone: str) -> dict: return httpx.post(BOT + "/pair", json={"phone": phone}, headers=_h(), timeout=40).json()
def square_jpeg(raw: bytes, zoom: float = 1.0) -> bytes | None:
    """Mittig quadratisch zuschneiden (zoom > 1 = naeher ran), 640x640 JPEG."""
    import subprocess, tempfile
    z = max(1.0, min(2.5, zoom))
    vf = f"thumbnail=90,crop='min(iw,ih)/{z}':'min(iw,ih)/{z}',scale=640:640"      # thumbnail: bei Video/GIF das typischste, scharfe Standbild
    with tempfile.NamedTemporaryFile(suffix=".bin") as t:
        t.write(raw); t.flush()
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", t.name, "-frames:v", "1", "-vf", vf, "-q:v", "3", "-f", "image2", "-c:v", "mjpeg", "pipe:1"], capture_output=True, timeout=40)
    return r.stdout if r.returncode == 0 and r.stdout else None
def bot_profile_pic_get() -> bytes | None:
    import base64
    try:
        r = httpx.get(BOT + "/profile_pic_get", headers=_h(), timeout=20)
        return base64.b64decode(r.json()["image_b64"]) if r.status_code == 200 else None
    except Exception: return None
def bot_profile_pic(raw: bytes, zoom: float = 1.0) -> str:
    import base64
    jpg = square_jpeg(raw, zoom)
    if not jpg: return "Das Bild konnte ich nicht zuschneiden, Chef."
    try: r = httpx.post(BOT + "/profile_pic", json={"image_b64": base64.b64encode(jpg).decode()}, headers=_h(), timeout=40)
    except Exception: return "Mein WhatsApp antwortet gerade nicht, Chef."
    return "Erledigt, ist jetzt mein Profilbild. Sieht gut aus, oder?" if r.status_code == 200 else "Hat nicht geklappt, Chef, WhatsApp hat das Bild abgelehnt."
def inbox(all_: bool = False) -> list:
    """Ungelesene Nachrichten anderer an den Chef (letzte 48 h), ohne Jarvis' eigene Nachrichten."""
    try: L = httpx.get(U + "/inbox", params={"all": "1" if all_ else "0"}, headers=_h(), timeout=8).json()
    except Exception: return []
    me = re.sub(r"\D", "", str(bot_status().get("me") or "").split(":")[0].split("@")[0])
    return [x for x in L if not (me and me in re.sub(r"\D", "", str(x.get("from", "")) + str(x.get("chat", ""))))]
def inbox_summary(spoken: bool = False) -> str:
    import asyncio, collections
    L = inbox()
    if not L: return "Keine neuen Nachrichten, Chef. Alles gelesen."
    by = collections.OrderedDict()
    for x in L: by.setdefault((x.get("group") or x["name"]), []).append(x)
    lines = []
    for who, xs in by.items():
        lines.append(f"{who}: " + " | ".join((f"{x['name']}: " if x.get("group") else "") + (x["text"] or f"[{x['kind']}]") + (f" [{x['kind']}]" if x["text"] and x["kind"] else "") for x in xs[-6:]))
    from jarvis.core.brain_graph import mask_codes
    raw = mask_codes("\n".join(lines))
    from jarvis.brain import codex_bridge
    prompt = (f"Fasse die ungelesenen WhatsApp-Nachrichten an den Chef zusammen ({len(L)} Nachrichten in {len(by)} Chats). Pro Chat ein kurzer Satz: wer, worum geht's, ob jemand auf eine Antwort wartet. "
              "Wichtiges zuerst. Locker, kein Markdown. " + ("Gesprochen, höchstens 5 Sätze." if spoken else "Als kurze Zeilen, eine pro Chat.") + "\n\n" + raw)
    try:
        out, _ = asyncio.run(codex_bridge.ask(prompt, context="", effort="low")); return out.strip()
    except Exception:
        return f"{len(L)} neue Nachrichten von: " + ", ".join(by.keys()) + "."
def bot_status_post(text: str) -> bool:
    try: return httpx.post(BOT + "/status_post", json={"text": text[:650]}, headers=_h(), timeout=40).status_code == 200
    except Exception: return False
def bot_document(data: bytes, name: str, to: str | None = None) -> bool:
    import base64, mimetypes
    mt = mimetypes.guess_type(name)[0] or "text/plain"
    try: return httpx.post(BOT + "/send", json={"to": to or owner(), "doc_b64": base64.b64encode(data).decode(), "file_name": name, "mimetype": mt}, headers=_h(), timeout=60).status_code == 200
    except Exception: return False
def bot_image(jpg: bytes, caption: str = "", to: str | None = None) -> bool:
    import base64
    try: return httpx.post(BOT + "/send", json={"to": to or owner(), "image_b64": base64.b64encode(jpg).decode(), "caption": caption}, headers=_h(), timeout=60).status_code == 200
    except Exception: return False
def bot_text(text: str, to: str | None = None) -> bool:
    try:
        from jarvis.core.waformat import wa; text = wa(text)       # **fett**/Tabellen -> WhatsApp-Format
    except Exception: pass
    try:
        response = httpx.post(BOT + "/send", json={"to": to or owner(), "text": text}, headers=_h(), timeout=30)
    except httpx.HTTPError:
        return False
    if response.status_code != 200:
        return False
    if to is None:
        # Owner notifications use the default recipient. Ordinary chat replies pass a JID.
        from jarvis.core import notice_context
        try: message_id = response.json().get("message_id")
        except ValueError: message_id = None
        notice_context.record("whatsapp", text, message_id)
    return True
def bot_voice_ogg(ogg: bytes, sec: float, wave: list, to: str | None = None) -> bool:
    import base64
    try: return httpx.post(BOT + "/send", json={"to": to or owner(), "audio_b64": base64.b64encode(ogg).decode(), "seconds": sec, "waveform": wave}, headers=_h(), timeout=60).status_code == 200
    except Exception: return False
def ogg_meta(ogg: bytes):
    """Dauer + Wellenform einer OGG-Datei (fuer Vorschauen)."""
    import subprocess, numpy as np
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ar", "16000", "-ac", "1", "pipe:1"], input=ogg, capture_output=True).stdout
    a = np.abs(np.frombuffer(pcm, dtype=np.int16).astype(np.float32)); ch = np.array_split(a, 64)
    rms = np.array([float(np.sqrt(np.mean(c ** 2))) if len(c) else 0.0 for c in ch])
    return len(a) / 16000, (rms / (rms.max() or 1) * 100).astype(int).tolist()

def voice_note(who: str = ""):
    """Neueste Sprachnachricht (von who, sonst irgendeine) -> dict mit name/ts/sec/b64 oder None."""
    try: L = httpx.get(U + "/voice_notes", headers=_h(), timeout=8).json()
    except Exception: return None
    if who:
        from rapidfuzz import fuzz
        w = who.lower(); L = [x for x in L if fuzz.partial_ratio(w, (x.get("name") or "").lower()) >= 80 or (x.get("group") and fuzz.partial_ratio(w, x["group"].lower()) >= 80)]
    if not L: return None
    v = max(L, key=lambda x: x["ts"])
    try: return httpx.get(U + "/voice_note", params={"id": v["id"]}, headers=_h(), timeout=15).json()
    except Exception: return None

def transcribe_note(v: dict) -> str:
    import base64, subprocess
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ar", "16000", "-ac", "1", "pipe:1"], input=base64.b64decode(v["b64"]), capture_output=True).stdout
    from jarvis.voice import stt
    import numpy as np
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    try:
        from jarvis.core.config import CFG; hint = CFG.get("ort", {}).get("name", "")
    except Exception: hint = ""
    segs, _ = stt.model("small").transcribe(a, language=None, beam_size=1, vad_filter=True, condition_on_previous_text=False, initial_prompt=hint or None)
    return " ".join(x.text.strip() for x in segs).strip()
