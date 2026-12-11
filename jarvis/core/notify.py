import os, httpx
def _api(m): return f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/{m}"
def _flow(dst, label):
    try:
        from jarvis.core import flows; flows.emit("r:ich", dst, label, "out")
    except Exception: pass
def _bot_on() -> bool:
    try:
        from jarvis.core import state
        if state.get("notify_channel", "auto") == "telegram": return False
        from jarvis.integrations import whatsapp; return bool(whatsapp.bot_status().get("connected"))
    except Exception: return False
def text(msg: str, *, urgent: bool = False):
    from jarvis.core import focus
    try:
        from jarvis.core.waformat import wa; msg = wa(msg)        # **fett**/Tabellen -> WhatsApp-Format
    except Exception: pass
    if not urgent and focus.defer(msg):
        return True
    try:
        from jarvis.core import watchfeed; watchfeed.push(msg, watchfeed.is_alert(msg, urgent))   # Uhr: Red Alert nur bei echten Warnungen
    except Exception: pass
    if _bot_on():
        from jarvis.integrations import whatsapp
        if whatsapp.bot_text(msg):
            from jarvis.core import transcript
            transcript.append("whatsapp", None, msg)
            _flow("y:WhatsApp", msg)
            return True
    _flow("y:Telegram", msg)
    response = httpx.post(_api("sendMessage"), data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": msg}, timeout=20)
    if response.is_success:
        try: body = response.json()
        except ValueError: return
        if body.get("ok"):
            from jarvis.core import notice_context, transcript
            notice_context.record("telegram", msg, body.get("result", {}).get("message_id"))
            transcript.append("telegram", None, msg)
            return True
    return False
def voice(ogg_path: str, caption: str = ""):
    if _bot_on():
        from jarvis.integrations import whatsapp
        ogg = open(ogg_path, "rb").read(); sec, wave = whatsapp.ogg_meta(ogg)
        if (not caption or whatsapp.bot_text(caption)) and whatsapp.bot_voice_ogg(ogg, sec, wave): return
    with open(ogg_path, "rb") as f:
        httpx.post(_api("sendVoice"), data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "caption": caption}, files={"voice": f}, timeout=60)

def call(msg: str, urgent: bool = False):
    """Anruf-Eskalation ueber das SIP-Telefon. Ruhezeit 22:00-06:30 (ausser urgent), max. 3 Anrufe/Stunde, sonst nur Telegram."""
    _flow("y:Telefon", "Ich rufe an: " + msg)
    import logging, time, datetime as dt, zoneinfo
    from jarvis.core import state
    log = logging.getLogger("jarvis.notify"); mob = os.environ.get("OWNER_MOBILE", "").split(",")[0].strip()
    now = dt.datetime.now(zoneinfo.ZoneInfo("Europe/Berlin")); h = now.hour + now.minute / 60
    quiet = (h >= 22.0 or h < 6.5) and not urgent
    recent = [t for t in state.get("call_log", []) if time.time() - t < 3600]
    if not mob or quiet or len(recent) >= 3:
        why = "keine Handynummer hinterlegt" if not mob else "Ruhezeit" if quiet else "Anruflimit erreicht"
        log.warning("Anruf unterdrueckt (%s): %s", why, msg); text(f"📞 {msg}" + ("" if mob else " (Anruf nicht möglich: Handynummer fehlt)"), urgent=True); return
    try:
        httpx.post("http://127.0.0.1:8081/call", json={"number": mob, "message": f"Chef, {msg}"}, timeout=10)
        state.put("call_log", recent + [time.time()]); text(f"📞 Ich rufe Sie an: {msg}", urgent=True)
    except Exception as e:
        log.error("Anruf fehlgeschlagen: %s", e); text(f"📞 {msg} (Anruf fehlgeschlagen)", urgent=True)
