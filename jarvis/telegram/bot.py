import asyncio, logging, os, tempfile, time
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from jarvis.core import router, state, notify
from jarvis.core.config import DATA
from jarvis.brain import codex_bridge
from jarvis.voice import stt, tts
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
for n in ("httpx","httpcore","telegram","apscheduler"): logging.getLogger(n).setLevel(logging.WARNING)
log = logging.getLogger("jarvis.telegram")
OWNER = int(os.environ["TELEGRAM_CHAT_ID"])

async def answer(text: str, reply_to: int | None = None) -> str:
    import httpx
    try:
        async with httpx.AsyncClient(timeout=150) as c:
            r = await c.post("http://127.0.0.1:8080/api/ask", json={"text": text, "device": "telegram", "reply_to": reply_to}, headers={"Authorization": "Bearer " + os.environ["INTERNAL_TOKEN"]})
            r.raise_for_status(); return r.json()["reply"]
    except Exception as e:
        log.error("core: %s", e); return "Mein Kern antwortet gerade nicht, Boss."

async def reply(update: Update, text: str, as_voice: bool):
    import asyncio as _a
    parts = [p.strip() for p in (text or "").split("\n\n") if p.strip()] or [text]
    for i, p in enumerate(parts):
        if i: await _a.sleep(0.9)
        await update.message.reply_text(p)
    if as_voice:
        try:
            pcm = await tts.synth(text, live=False)
            p = tempfile.mktemp(suffix=".ogg"); tts.pcm_to_ogg(pcm, p)
            with open(p, "rb") as f: await update.message.reply_voice(f)
            os.remove(p)
        except Exception as e: log.error("tts: %s", e)

def owner_only(fn):
    async def w(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not update.effective_chat or update.effective_chat.id != OWNER:
            state.put("denied", state.get("denied", 0) + 1); return
        return await fn(update, ctx)
    return w

@owner_only
async def on_text(update, ctx):
    t = update.message.text
    if t.lower().strip(" .!") == "falsch ausgelöst": return await update.message.reply_text(await answer("falsch ausgelöst"))
    quoted = update.message.reply_to_message
    await reply(update, await answer(t, quoted.message_id if quoted else None), state.get("voice_reply", False))

@owner_only
async def on_voice(update, ctx):
    f = await (update.message.voice or update.message.audio).get_file()
    p = tempfile.mktemp(suffix=".ogg"); await f.download_to_drive(p)
    text = None
    try:
        import httpx, subprocess
        pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", p, "-f", "s16le", "-ar", "16000", "-ac", "1", "pipe:1"], capture_output=True).stdout
        async with httpx.AsyncClient(timeout=10) as c: text = (await c.post("http://127.0.0.1:8080/api/stt", content=pcm, headers={"Authorization": "Bearer " + os.environ["INTERNAL_TOKEN"]})).json().get("text")
    except Exception: text = None
    if text is None: text = await asyncio.to_thread(stt.transcribe, p)
    os.remove(p)
    if not text: return await update.message.reply_text("Da war nichts zu verstehen, Boss.")
    await update.message.reply_text(f"🎤 {text}")
    quoted = update.message.reply_to_message
    await reply(update, await answer(text, quoted.message_id if quoted else None), True)

@owner_only
async def cmd_status(update, ctx):
    from jarvis.voice.tts import gemini_available, _state
    lim = codex_bridge.limited_until()
    await update.message.reply_text(
        f"Jarvis läuft.\nStumm: {'ja' if state.muted() else 'nein'}\nChatGPT: {'Limit' if time.time()<lim else 'ok' if codex_bridge.configured() else 'Anmeldung fehlt'}\n"
        f"Stimme: {'Gemini Charon' if gemini_available() else 'Ersatzstimme (Gemini-Limit)'} (Latenz {_state().get('lat','?')} s)\n"
        f"Sprachantworten in Text-Chat: {'an' if state.get('voice_reply', False) else 'aus'}\nFremde Nachrichten ignoriert: {state.get('denied',0)}")

@owner_only
async def cmd_mute(update, ctx):
    mins = int(ctx.args[0]) if ctx.args and ctx.args[0].isdigit() else None
    state.put("mute_until", time.time() + mins * 60 if mins else -1)
    await update.message.reply_text(f"Stumm{' für %d Minuten' % mins if mins else ''}, Boss.")

@owner_only
async def cmd_unmute(update, ctx):
    state.put("mute_until", 0); await update.message.reply_text("Ich höre wieder zu, Boss.")

@owner_only
async def cmd_stimme(update, ctx):
    on = bool(ctx.args) and ctx.args[0].lower() == "an"
    state.put("voice_reply", on); await update.message.reply_text(f"Sprachantworten auf Text: {'an' if on else 'aus'}.")

@owner_only
async def cmd_falsch(update, ctx):
    await update.message.reply_text(await answer("falsch ausgelöst"))

_NETERR = []
async def on_error(update, ctx):
    """Haengt die Netzverbindung dauerhaft (z. B. nach DNS-Aussetzer), Dienst beenden -> systemd startet ihn frisch. Kein Dauer-Fehlerlog mehr."""
    import time, logging
    from telegram.error import NetworkError
    if isinstance(ctx.error, NetworkError):
        now = time.time(); _NETERR.append(now); _NETERR[:] = [t for t in _NETERR if now - t < 300]
        if len(_NETERR) >= 8: logging.getLogger("jarvis.telegram").error("Netzwerk dauerhaft gestoert - Neustart"); os._exit(1)
        return
    logging.getLogger("jarvis.telegram").error("Fehler: %s", str(ctx.error)[:200])

def main():
    app = Application.builder().token(os.environ["TELEGRAM_TOKEN"]).build()
    app.add_error_handler(on_error)
    app.add_handler(CommandHandler("status", cmd_status)); app.add_handler(CommandHandler("mute", cmd_mute))
    app.add_handler(CommandHandler("unmute", cmd_unmute)); app.add_handler(CommandHandler("stimme", cmd_stimme)); app.add_handler(CommandHandler("falsch", cmd_falsch))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.run_polling(allowed_updates=["message"])
if __name__ == "__main__": main()
