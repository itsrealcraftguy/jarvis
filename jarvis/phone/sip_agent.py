"""Jarvis-Telefon: SIP-Konto an der FRITZ!Box (IP-Telefon 'Jarvis'). Eingehende Anrufe -> Gespraech; ausgehende per HTTP (127.0.0.1:8081)."""
import asyncio, hmac, io, json, logging, os, queue, re, tempfile, threading, time, wave, http.server
import numpy as np, httpx, pjsua2 as pj
from jarvis.core.config import CFG
from jarvis.core import notify
from jarvis.integrations import business_calls, phone_messages
from jarvis.phone.business_dialog import Dialog
log = logging.getLogger("jarvis.phone"); logging.basicConfig(level=logging.INFO)
for _n in ("httpx","httpcore"): logging.getLogger(_n).setLevel(logging.WARNING)
CORE = "http://127.0.0.1:8080"; TOK = lambda: {"Authorization": "Bearer " + os.environ["INTERNAL_TOKEN"]}
USER, PASSWORD, REG = os.environ.get("FRITZ_SIP_USER", "jarvis"), os.environ["FRITZ_SIP_PASSWORD"], os.environ.get("FRITZ_HOST", "fritz.box")
ALLOW = [x for x in os.environ.get("OWNER_MOBILE", "").replace(" ", "").split(",") if x]     # Endziffern/Nummern, die anrufen duerfen (leer = alle, mit Telegram-Meldung)
SR = 16000; FRAME = 320            # 20 ms @ 16 kHz
def ask(text): return httpx.post(f"{CORE}/api/ask", json={"text": text, "device": "phone"}, headers=TOK(), timeout=120).json().get("reply")
from scipy.signal import butter, sosfilt
_SOS = butter(6, 7000, btype="low", fs=24000, output="sos")       # Tiefpass vor dem Heruntertakten 24 -> 16 kHz (sonst Aliasing = Zischeln/undeutlich)
TARGET_RMS = float(os.environ.get("PHONE_TARGET_RMS", 4200))      # Telefon braucht mehr Pegel als Mikro-Wiedergabe (vorher 2300 = zu leise)
_G = {"v": None}                                                   # gleitende Verstaerkung ueber alle Saetze eines Gespraechs (kein Lautstaerke-Springen)
def _to16(a, zi=None):
    y, zi = sosfilt(_SOS, a, zi=zi if zi is not None else np.zeros((_SOS.shape[0], 2)))
    n = int(len(y) * SR / 24000)
    return (np.interp(np.linspace(0, len(y) - 1, n), np.arange(len(y)), y) if n >= 2 else y[:0]), zi
def _softclip(a): return 30000.0 * np.tanh(a / 30000.0)
def _update_gain(rms: float):
    g = min(max(TARGET_RMS / (rms or 1.0), 0.4), 4.0)
    _G["v"] = g if _G["v"] is None else 0.5 * _G["v"] + 0.5 * g
    return _G["v"]
def say_pcm(text) -> bytes:
    """-> PCM 16 kHz s16le"""
    r = httpx.post(f"{CORE}/api/tts", json={"text": text, "engine": "fast"}, headers=TOK(), timeout=60); a = np.frombuffer(r.content, dtype=np.int16).astype(np.float32)
    from jarvis.core import state
    g = _update_gain(float(np.sqrt(np.mean(a ** 2)))) * float(state.get("phone_gain", 1.0))
    a, _ = _to16(a * g); a = _softclip(a)
    log.info("Telefon-Ausgabe: Pegel RMS %.0f, Spitze %.0f (gain %.2f)", float(np.sqrt(np.mean(a ** 2))), float(np.abs(a).max()), g)
    return a.astype(np.int16).tobytes()
HINT_PHRASE = {"r:kalender": "Moment, Chef, ich sehe kurz in Ihren Kalender.", "r:schule": "Sekunde, ich schaue kurz in EduPage nach.", "r:mails": "Ich sehe kurz in Ihre Mails, Chef.",
               "r:zuhause": "Einen Moment, Chef.", "r:system": "Ich prüfe das kurz, Chef.", "r:wissen": "Lass mich kurz nachdenken, Chef.", "r:gespraeche": "Gute Frage, Chef. Einen Moment."}
TOOL_PHRASE = {"kalender_termine": "Ich sehe in Ihren Kalender.", "kalender_eintragen": "Ich trage das gerade ein.", "stundenplan": "Ich sehe in Ihren Stundenplan.", "proben_und_tests": "Ich sehe nach Ihren Proben.",
               "hausaufgaben": "Ich sehe bei den Hausaufgaben nach.", "gmail_suchen": "Ich durchsuche Ihre Mails.", "gmail_lesen": "Ich lese die Mail kurz.", "gmail_entwurf": "Ich schreibe den Entwurf.",
               "whatsapp_vorschlagen": "Ich formuliere die Nachricht.", "whatsapp_sprachnachricht_vorschlagen": "Ich spreche die Nachricht ein.", "jarvis_befehl": "Ich kümmere mich drum.",
               "WebSearch": "Ich schaue kurz im Internet nach.", "web_search": "Ich schaue kurz im Internet nach.", "WebFetch": "Ich lese mir das kurz durch.", "web_fetch": "Ich lese mir das kurz durch."}
GUARD_TEXT = "Hallo, hier ist Jarvis, der persönliche Assistent meines Besitzers. Ich spreche ausschließlich mit ihm. Bitte kontaktiere ihn direkt. Auf Wiederhören."
KEEPALIVE = ["Bin gleich so weit, Chef.", "Noch einen kleinen Moment.", "Fast fertig, Chef.", "Ich bin noch dran."]
_FILL: dict = {}
def filler_pcm(phrase: str) -> bytes:
    """Kurze Zwischensaetze, einmal erzeugt und dann sofort abspielbar."""
    if phrase not in _FILL: _FILL[phrase] = say_pcm(phrase)
    return _FILL[phrase]
QUICK = [(r"^(hallo|hi|hey|hey jarvis|hallo jarvis|jarvis|servus|moin|na|yo|jo|guten (morgen|tag|abend))( jarvis)?$", ["Chef. Was steht an?", "Bin da, Chef. Was brauchen Sie?", "Ich höre, Chef."]),
         (r"^(danke|dankeschön|danke dir|danke jarvis|merci|thx)$", ["Dafür bin ich da.", "Jederzeit, Chef.", "Keine Ursache."]),
         (r"^(ok|okay|alles klar|gut|passt|super|cool|nice|geil)$", ["Alles klar.", "Läuft.", "Top."]),
         (r"^(bist du (noch )?da|hörst du mich|hallo\?)$", ["Ja, bin da, Chef.", "Ich höre Sie, Chef."])]
def quick_reply(text: str):
    import random
    t = re.sub(r"[^\wäöüß ?]", "", text.lower()).strip()
    for rx, opts in QUICK:
        if re.match(rx, t): return random.choice(opts)
    return None
def warm_fillers():
    for p in [GUARD_TEXT] + list(HINT_PHRASE.values()) + list(TOOL_PHRASE.values()) + KEEPALIVE + [o for _, opts in QUICK for o in opts]:
        try: filler_pcm(p)
        except Exception: pass

def speak_stream_to(port, text: str):
    """Antwort gestreamt abspielen: Tiefpass + Softclip; Verstaerkung = gleitender Wert aus den vorherigen Saetzen (kein Springen), am Ende mit dem Pegel dieses Satzes nachgefuehrt."""
    from jarvis.core import state
    g = (_G["v"] or 1.0) * float(state.get("phone_gain", 1.0)); carry = b""; zi = None; ss = 0.0; cnt = 0
    with httpx.stream("POST", f"{CORE}/api/tts_stream", json={"text": text}, headers=TOK(), timeout=httpx.Timeout(60, read=60)) as r:
        for ch in r.iter_bytes():
            data = carry + ch; n = (len(data) // 2) * 2; carry = data[n:]; data = data[:n]
            if not data: continue
            a = np.frombuffer(data, dtype=np.int16).astype(np.float32); ss += float(np.sum(a ** 2)); cnt += len(a)
            a, zi = _to16(a * g, zi)
            if len(a) < 1: continue
            port.speak(_softclip(a).astype(np.int16).tobytes())
    if cnt > 4800:
        new = _update_gain(float(np.sqrt(ss / cnt))); log.info("Telefon-Ausgabe: Satz %.1fs, Gain %.2f -> naechster %.2f", cnt / 24000, g, new)
PHONE_SPK_THR = float(os.environ.get("PHONE_SPK_THR", 0.22))     # Telefonband: niedrigere Schwelle als am Mikro
USE_PC = os.environ.get("PHONE_USE_PC", "0") == "1"             # optional schneller ueber PC-GPU; Standard: alles allein auf dem HP Mini
PHONE_PROMPT = "Jarvis, Chef, Witz, Kalender, Termin, Timer, Licht, Wetter, Mails, WhatsApp, Hausaufgaben, Probe, Stundenplan."   # Woerterliste: weniger Verhoerer (Meis->Mails, Sitz->Witz)
def stt(pcm: bytes) -> str:
    if USE_PC:
        try:
            j = httpx.post(f"{CORE}/api/stt", content=pcm, headers=TOK(), timeout=1.5).json()
            if j.get("spk") is not None and j["spk"] < PHONE_SPK_THR: log.info("Stimme passt nicht zum Besitzer (%.2f) - ignoriert", j["spk"]); return ""
            if j.get("text") is not None: return j["text"]
        except Exception: pass
    from jarvis.voice import stt as S
    t0 = time.time(); r = S.transcribe_phone(pcm, prompt=PHONE_PROMPT); log.info("STT lokal %.2fs: %r", time.time() - t0, r); return r

NO_REC = re.compile(r"(nicht|kein\w*)\s.{0,40}(aufgenommen|aufnehm|aufnahme|aufgezeichnet|aufzeichn|mitschnitt|mitgeschnitten)|(aufnahme|aufzeichnung)\s.{0,20}(aus|stopp|beenden|löschen|nicht)|verklag|anwalt|datenschutz|widersprech|widerspruch|einverstanden\s+bin ich nicht|bin nicht einverstanden", re.I)
YES_REC = re.compile(r"^\W*(ja|jo|jap|jep|jup|klar|okay|ok|o\.k\.|gerne?|einverstanden|in ordnung|passt|darfst du|mach ruhig|natürlich|sicher)\b", re.I)
def _short(t: str, n: int = 3, maxc: int = 380) -> str:
    """Telefon-Antwort fuer Gaeste kurz halten (keine 500 Stellen Pi vorlesen)."""
    parts = re.split(r"(?<=[.!?])\s+", (t or "").strip()); out = " ".join(parts[:n])
    return out if len(out) <= maxc else out[:maxc].rsplit(" ", 1)[0] + " …"

def _send_call_recording(pcm: bytes, who: str):
    """Aufnahme als Sprachnachricht an den Chef (WhatsApp, Jarvis-Nummer); Telegram als Reserve."""
    import subprocess
    try:
        a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32); sec = len(a) / SR
        ch = np.array_split(np.abs(a), 64); rms = np.array([float(np.sqrt(np.mean(c ** 2))) if len(c) else 0.0 for c in ch]); wave = (rms / (rms.max() or 1) * 100).astype(int).tolist()
        ogg = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0", "-ar", "48000", "-c:a", "libopus", "-b:a", "32k", "-application", "voip", "-f", "ogg", "pipe:1"],
                             input=pcm, capture_output=True, check=True).stdout
        from jarvis.integrations import whatsapp
        if not whatsapp.bot_voice_ogg(ogg, sec, wave): log.warning("Aufnahme: WhatsApp-Versand fehlgeschlagen")
    except Exception as e: log.warning("Anrufaufnahme: %s", str(e)[:120])

class Port(pj.AudioMediaPort):
    def __init__(self):
        super().__init__(); self.rx = queue.Queue(); self.tx = bytearray(); self.lock = threading.Lock()
        self.listen = True
        f = pj.MediaFormatAudio(); f.type = pj.PJMEDIA_TYPE_AUDIO; f.init(pj.PJMEDIA_FORMAT_PCM, SR, 1, 20000, 16, 0, 0)
        self.createPort("jarvis", f)
    def onFrameReceived(self, frame):
        if not self.listen:
            return
        try:
            b = bytes(bytearray(x & 0xFF for x in frame.buf)); self.rx.put_nowait(b)
            if getattr(self, "rec", None) is not None: self.rec["rx"].append(b)
        except Exception: pass
    def start_rec(self): self.rec = {"rx": [], "tx": []}
    def stop_rec(self) -> bytes:
        """Beide Seiten zusammenmischen (je 20-ms-Rahmen) -> PCM 16 kHz mono."""
        r = getattr(self, "rec", None); self.rec = None
        if not r: return b""
        n = max(len(r["rx"]), len(r["tx"]))
        def arr(L): return np.concatenate([np.frombuffer(x.ljust(FRAME * 2, b"\x00")[:FRAME * 2], dtype=np.int16) for x in L] + [np.zeros(FRAME * (n - len(L)), np.int16)]).astype(np.int32)
        if n == 0: return b""
        return np.clip(arr(r["rx"]) + arr(r["tx"]), -32768, 32767).astype(np.int16).tobytes()
    def onFrameRequested(self, frame):
        now = time.time(); self.dt = getattr(self, "dt", []); 
        if getattr(self, "_t", None): self.dt.append(now - self._t)
        self._t = now
        with self.lock:
            chunk = bytes(self.tx[:FRAME * 2]); del self.tx[:FRAME * 2]
        if len(chunk) < FRAME * 2: chunk += b"\x00" * (FRAME * 2 - len(chunk))
        if getattr(self, "rec", None) is not None: self.rec["tx"].append(chunk)
        bv = pj.ByteVector(); [bv.append(x) for x in chunk]; frame.buf = bv; frame.size = len(chunk); frame.type = pj.PJMEDIA_FRAME_TYPE_AUDIO
    def speak(self, pcm: bytes):
        with self.lock: self.tx += pcm
    def speaking(self) -> bool:
        with self.lock: return len(self.tx) > 0
    def stop_speaking(self):
        with self.lock: self.tx.clear()

class Call(pj.Call):
    def __init__(self, acc, cid=pj.PJSUA_INVALID_ID, greeting=None, hangup_after=False, message_pcm=None, business=None):
        super().__init__(acc, cid); self.port = None; self.greeting = greeting; self.active = False; self.who = ""; self.hangup_after = hangup_after
        self.message_pcm = message_pcm
        self.business = business
        self.ringing_done = threading.Event() if message_pcm is not None or business else None
    def onCallState(self, prm):
        ci = self.getInfo()
        log.info("Anruf-Status: %s %s", ci.stateText, "Ausgehender Auftrag" if self.ringing_done else ci.remoteUri)
        if ci.state == pj.PJSIP_INV_STATE_DISCONNECTED and self.port is not None and getattr(self.port, "dt", None):
            d = np.array(self.port.dt) * 1000; log.info("Audio-Takt: n=%d mittel %.1f ms, max %.0f ms, >40ms: %d", len(d), d.mean(), d.max(), int((d > 40).sum()))
        if self.ringing_done and ci.state in (pj.PJSIP_INV_STATE_CONFIRMED, pj.PJSIP_INV_STATE_DISCONNECTED):
            self.ringing_done.set()
        if ci.state == pj.PJSIP_INV_STATE_CONFIRMED and not self.active: self.active = True; threading.Thread(target=self.talk, daemon=True).start()
        if ci.state == pj.PJSIP_INV_STATE_DISCONNECTED:
            connected = self.active
            self.active = False
            if self.ringing_done and self in CALLS:
                CALLS.remove(self)
            if self.business and not connected:
                threading.Thread(target=self.business._report,
                                 args=("Der Betrieb hat den Anruf nicht angenommen.",), daemon=True).start()
    def onCallMediaState(self, prm):
        ci = self.getInfo()
        for i, mi in enumerate(ci.media):
            if mi.type == pj.PJMEDIA_TYPE_AUDIO and mi.status == pj.PJSUA_CALL_MEDIA_ACTIVE:
                if self.port is None: self.port = Port()
                am = pj.AudioMedia.typecastFromMedia(self.getMedia(i))
                am.startTransmit(self.port); self.port.startTransmit(am)
    def hang(self):
        try: p = pj.CallOpParam(); self.hangup(p)
        except Exception: pass
    def limit_ringing(self):
        if not self.ringing_done.wait(25):
            ep.libRegisterThread("ring-timeout")
            if self.isActive() and not self.ringing_done.is_set():
                self.hang()
    def screen(self, language: str = "de", max_wait: float = 2.4, cap_s: float = 7.0):
        """Ausgehender Anruf: erst zuhoeren, bevor Jarvis spricht. -> ("mailbox"|"human", text).
        Stille oder kurzes "Hallo?" = Mensch; lange Ansage mit Mailbox-Saetzen oder Piepton = Mailbox."""
        from jarvis.phone import mailbox as MB
        if self.port is None: return "human", ""
        while not self.port.rx.empty():                   # Freizeichen/Early Media von vor dem Abheben verwerfen
            try: self.port.rx.get_nowait()
            except queue.Empty: break
        det = MB.BeepDetector(); floor = 150.0; buf = []; voiced = 0; silent = 0; started = False; beep = False; t0 = time.time()
        while self.active:
            try: fr = self.port.rx.get(timeout=0.3)
            except queue.Empty:
                if not started and time.time() - t0 > max_wait: break
                continue
            if det.feed(fr): beep = True; break
            e = MB.rms(fr)
            if e > max(floor * 3.0, 450): voiced += 1; silent = 0; started = True
            else:
                silent += 1
                if not started: floor = 0.98 * floor + 0.02 * e
            if started: buf.append(fr)
            if not started and time.time() - t0 > max_wait: break
            if started and silent >= 35 and voiced >= 5: break           # 0,7 s Pause = Satzende
            if started and len(buf) >= 50 * cap_s: break
        speech = voiced * 0.02; text = ""
        if buf and speech >= 1.6 and not beep:                            # kurzes "Hallo?" nicht erst transkribieren
            try:
                from jarvis.voice import stt as STT
                if language == "de": text = STT.transcribe_phone(b"".join(buf)).strip()
                else:
                    audio = np.frombuffer(b"".join(buf), dtype=np.int16).astype(np.float32) / 32768.0
                    segs, _ = STT.model("small").transcribe(audio, language=language, beam_size=1, vad_filter=True, condition_on_previous_text=False)
                    text = " ".join(x.text.strip() for x in segs)
            except Exception as e: log.warning("Abheben-STT: %s", type(e).__name__)
        kind = MB.classify(speech, text, beep)
        log.info("Abheben geprueft: %s (%.1f s Sprache, Piepton=%s) %r", kind, speech, beep, text[:90])
        return kind, text
    def leave_voicemail(self, pcm: bytes):
        """Mailbox erkannt: auf den Piepton (oder Stille nach der Ansage) warten, Nachricht aufsprechen, auflegen."""
        from jarvis.phone import mailbox as MB
        def nxt(t):
            try: return self.port.rx.get(timeout=t)
            except queue.Empty: return None
        how = MB.wait_ready(nxt, lambda: self.active)
        log.info("Mailbox: bereit zum Aufsprechen (%s)", how)
        if not self.active: return
        time.sleep(0.3); self.port.speak(pcm)
        deadline = time.monotonic() + len(pcm) / (SR * 2) + 3
        while self.active and self.port.speaking() and time.monotonic() < deadline: time.sleep(0.05)
        time.sleep(0.5); self.hang()
    def play_phone_message(self):
        try:
            if self.port is None or not self.active:
                return
            kind, _ = self.screen()
            if kind == "mailbox":
                self.leave_voicemail(self.message_pcm); return
            while not self.port.rx.empty(): self.port.rx.get_nowait()
            self.port.speak(self.message_pcm)
            deadline = time.monotonic() + len(self.message_pcm) / (SR * 2) + 2
            while self.active and self.port.speaking() and time.monotonic() < deadline:
                time.sleep(0.05)
            time.sleep(0.35)
        finally:
            if self.active:
                self.hang()
    def business_talk(self):
        language = self.business.plan["country"]

        def speak(text):
            if not self.active:
                return
            self.port.speak(_speech_pcm(text, language=language))
            end = time.monotonic() + 40
            while self.active and self.port.speaking() and time.monotonic() < end:
                time.sleep(0.05)

        def hear(seconds):
            self.port.listen = True
            try:
                return self._hear(max_s=seconds, end_silence=38, language=language)
            finally:
                self.port.listen = False
                with self.port.rx.mutex:
                    self.port.rx.queue.clear()

        try:
            if self.port and self.active:
                kind, said = self.screen(language=language)
                if kind == "mailbox":
                    self.business._report("Beim Betrieb lief nur eine Ansage bzw. Mailbox" + (f" („{said[:120]}“)" if said else "") + ". Ich habe nichts hinterlassen und aufgelegt.")
                    return
                self.port.listen = False
                with self.port.rx.mutex:
                    self.port.rx.queue.clear()
                self.business.run(speak, hear, lambda: self.active)
            else:
                self.business._report("Das Telefonat konnte ohne Audioverbindung nicht geführt werden.")
        except Exception as error:
            log.warning("Betriebsanruf abgebrochen: %s", type(error).__name__)
            self.business._report("Das Telefonat ist abgebrochen. Falls Sie schon zugesagt haben, prüfen Sie die Bestätigung beim Betrieb.")
        finally:
            if self.active:
                self.hang()
    def inbound_greeting(self):
        try: h = httpx.get(f"{CORE}/api/open", headers=TOK(), timeout=4).json().get("hint", "")
        except Exception: h = ""
        return ("Jarvis hier, Chef. " + h) if h else "Ja, Chef?"
    def answer_streamed(self, text):
        """Antwort satzweise sprechen, sobald der erste Satz fertig ist (ChatGPT streamt); lokale Antworten kommen als ein Stueck."""
        sq = queue.Queue()
        def reader():
            try:
                with httpx.stream("POST", f"{CORE}/api/ask_stream", json={"text": text, "device": "phone"}, headers=TOK(), timeout=httpx.Timeout(130, read=130)) as r:
                    for ln in r.iter_lines():
                        if ln: sq.put(json.loads(ln))
            except Exception as e: sq.put({"err": str(e)[:100]})
        threading.Thread(target=reader, daemon=True).start()
        t0 = time.time(); said = False; final = None; hint = None; last_talk = t0; used = set(); keep_i = 0
        def say(phrase):
            nonlocal last_talk
            if phrase in used: return
            used.add(phrase); self.port.speak(filler_pcm(phrase)); last_talk = time.time()
        while True:
            try: m = sq.get(timeout=0.1)
            except queue.Empty:
                now = time.time()
                if not said and len(used) == 0 and now - t0 > 1.1: say(HINT_PHRASE.get(hint, "Einen Moment, Chef."))
                elif not said and used and now - last_talk > 7 and not self.port.speaking(): say(KEEPALIVE[keep_i % len(KEEPALIVE)]); keep_i += 1
                if now - t0 > 125: break
                continue
            if "hint" in m: hint = m["hint"]
            elif "tool" in m:
                ph = TOOL_PHRASE.get(m["tool"].split("__")[-1])
                if ph and not said and time.time() - last_talk > 2.5: say(ph)
            elif "s" in m: speak_stream_to(self.port, m["s"]); said = True
            elif "done" in m: final = m["done"]; break
            else: break
        if not said: speak_stream_to(self.port, final or "Da bin ich gerade überfragt, Chef.")
    def verify_listen(self):
        """Bestaetigungsanruf: bis 75 s zuhoeren, Ziffern erkennen, Code per Nachricht an den Chef. Code wird NICHT ins Log geschrieben."""
        buf = []; t0 = time.time(); pressed = 0; last_chk = t0; mark = []
        DIG = {"null": "0", "zero": "0", "eins": "1", "one": "1", "zwei": "2", "two": "2", "drei": "3", "three": "3", "vier": "4", "four": "4", "fünf": "5", "five": "5",
               "sechs": "6", "six": "6", "sieben": "7", "seven": "7", "acht": "8", "eight": "8", "neun": "9", "nine": "9"}
        PRESS = re.compile(r"(?:taste|drücke?n?(?: sie)?(?: die| auf)?|press|tippe?(?: auf)?)\s+(\d|sieben|seven|eins|one|zwei|two|drei|three|vier|four|fünf|five|sechs|six|acht|eight|neun|nine)\b", re.I)   # direkt nach Taste/druecke; keine 0 (Fehlerkennung)
        def dial(d, why):
            nonlocal pressed
            try: self.dialDtmf(d); pressed += 1; mark.append(len(buf)); log.info("Bestaetigungsanruf: Taste %s gedrueckt (%s)", d, why)
            except Exception as e: log.warning("DTMF: %s", str(e)[:80])
        while self.active and time.time() - t0 < 90:
            try: buf.append(self.port.rx.get(timeout=0.2))
            except queue.Empty: pass
            now = time.time()
            if pressed < 2 and now - last_chk > 2.0 and len(buf) > 100:        # alle 2 s die letzten 8 s anhoeren: "Taste 7 druecken" -> 7 druecken
                last_chk = now
                try:
                    from jarvis.voice import stt as S
                    a8 = np.frombuffer(b"".join(buf[-400:]), dtype=np.int16).astype(np.float32) / 32768.0
                    tx = " ".join(x.text for x in S.model("base").transcribe(a8, language=None, beam_size=1, vad_filter=True)[0])
                    m = PRESS.search(tx)
                    if m and not pressed: d = m.group(1).lower(); dial(DIG.get(d, d), "Ansage gehoert"); last_chk = now + 6
                except Exception as e: log.warning("verify live: %s", str(e)[:80])
            if not pressed and now - t0 > 12: dial("7", "Rueckfall nach 12 s")
        self.hang()
        from jarvis.core import state as _st
        _st.put("verify_until", 0)
        pcm = b"".join(buf[mark[-1]:] if mark and len(buf) - mark[-1] > 150 else buf); a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        try:
            from jarvis.voice import stt as S
            segs, _ = S.model("small").transcribe(a, language=None, beam_size=5, vad_filter=True, initial_prompt="Your WhatsApp code is. Dein WhatsApp-Code lautet.")
            txt = " ".join(x.text.strip() for x in segs)
        except Exception as e: txt = ""; log.error("verify stt: %s", str(e)[:80])
        words = {"null": "0", "zero": "0", "oh": "0", "eins": "1", "one": "1", "zwei": "2", "two": "2", "drei": "3", "three": "3", "vier": "4", "four": "4", "fünf": "5", "five": "5",
                 "sechs": "6", "six": "6", "sieben": "7", "seven": "7", "acht": "8", "eight": "8", "neun": "9", "nine": "9"}
        seq = "".join(words.get(w, w) for w in re.findall(r"[a-zäöü]+|\d", txt.lower()) if (w in words or w.isdigit()))
        code = seq[:6] if len(seq) >= 6 else ""
        log.info("Bestaetigungsanruf beendet (%.0f s Audio, Code erkannt: %s)", len(a) / SR, bool(code))
        msg = (f"📞 Bestätigungsanruf mitgehört. Code: {code[:3]}-{code[3:]}" if code else "📞 Bestätigungsanruf mitgehört, aber keinen sicheren Code erkannt.") + (f"\nGehört: „{txt[:220]}“" if txt else "")
        try: notify.text(msg)
        except Exception: pass
    def _record_message(self, max_s: float = 90, end_quiet_s: float = 3.0, start_s: float = 10.0):
        """Anrufbeantworter: Nachricht nach dem Ton aufnehmen (Energie-VAD), Ende nach Stille. -> (pcm, Sekunden Sprache)."""
        while not self.port.rx.empty():
            try: self.port.rx.get_nowait()
            except queue.Empty: break
        floor = 150.0; buf = []; voiced = 0; silent = 0; started = False; t0 = time.time(); frames = 0; peak = 0.0
        while self.active and time.time() - t0 < max_s:
            try: fr = self.port.rx.get(timeout=0.5)
            except queue.Empty: continue
            a = np.frombuffer(fr, dtype=np.int16); e = float(np.sqrt(np.mean(a.astype(np.float32) ** 2))) if len(a) else 0
            frames += 1; peak = max(peak, e)
            if e > max(floor * 3.0, 450): voiced += 1; silent = 0; started = True
            else:
                silent += 1
                if not started: floor = 0.98 * floor + 0.02 * e
            if started: buf.append(fr)
            if not started and time.time() - t0 > start_s: break
            if started and silent >= end_quiet_s * 50: break
        log.info("Anrufbeantworter-Aufnahme: %.1f s Sprache, %d Rahmen, lautester %.0f, Grundrauschen %.0f, aktiv=%s",
                 voiced * 0.02, frames, peak, floor, self.active)
        return b"".join(buf), voiced * 0.02
    def guard_speak(self):
        """JARVIS Call Guard: fremde/unbekannte Nummer. Kein ChatGPT. Ist der Anrufbeantworter an (und kein Dauer-Anrufer),
        darf der Anrufer nach dem Ton eine Nachricht hinterlassen: lokal abgeschrieben, nur der Text geht an den Chef."""
        from jarvis.phone import voicemail as VM
        self.vm_entry = None
        try:
            time.sleep(0.8)
            key = re.sub(r"\D", "", getattr(self, "caller", "") or "anon")[-9:] or "anon"
            from jarvis.core import state as _stv
            prev = (_stv.get("guard_seen", {}) or {}).get(key) or {}
            pester = time.time() - prev.get("t", 0) < 3600 and prev.get("n", 0) >= 2 and not getattr(self, "vm_test", False)
            if VM.enabled() and not pester:
                self.port.speak(filler_pcm(VM.ANSAGE)); self.wait_speech_done()
                self.port.speak(VM.beep_pcm()); self.wait_speech_done()
                pcm, sec = self._record_message()
                text = ""
                if sec >= 0.6:
                    try:
                        from jarvis.voice import stt as STT
                        text = STT.transcribe_phone(pcm).strip()
                    except Exception as e: log.warning("Anrufbeantworter-STT: %s", type(e).__name__)
                pcm = b""                                               # Audio wird nicht gespeichert
                if sec >= 0.6:                                          # zuerst sichern (Anrufer legt oft waehrend des Danke auf)
                    self.vm_entry = VM.save(getattr(self, "caller", ""), text, sec)
                    log.info("Anrufbeantworter: %.1f s Nachricht gespeichert", sec)
                if self.active:
                    self.port.speak(filler_pcm(VM.DANKE)); self.wait_speech_done(); time.sleep(0.3)
            else:
                self.port.speak(filler_pcm(GUARD_TEXT))
                t0 = time.time()
                while self.port.speaking() and time.time() - t0 < 20: time.sleep(0.05)
                time.sleep(0.6)
        except Exception as e: log.warning("Call Guard: %s", e)
        finally:
            self.hang()
            who = getattr(self, "caller", "") or "unterdrückte Nummer"
            log.info("Call Guard: Anruf von %s abgewiesen", who)
            if getattr(self, "caller", ""):
                from jarvis.core import state as _st; _st.put("guard_last", {"num": self.caller, "t": time.time()})
            hint = " Einmal durchlassen (eine Frage, nichts Privates): „lass ihn einmal durch“. Für immer sperren: „sperr die Nummer“." if getattr(self, "caller", "") else ""
            from jarvis.core import state as _st2
            key = re.sub(r"\D", "", getattr(self, "caller", "") or "anon")[-9:] or "anon"
            seen = _st2.get("guard_seen", {}) or {}; now = time.time()
            seen = {k: v for k, v in seen.items() if now - v.get("t", 0) < 3600}
            e = seen.get(key) or {"t": now, "n": 0}; e["n"] += 1; first = now - e["t"] > 900 or e["n"] == 1
            if first: e = {"t": now, "n": 1}
            seen[key] = e; _st2.put("guard_seen", seen)
            if getattr(self, "vm_entry", None): txt = VM.notice(self.vm_entry) + (hint if first else "")
            elif first: txt = f"🛡️ Call Guard: {who} hat um {time.strftime('%H:%M')} angerufen. Ich habe nur kurz gesagt, dass ich ausschließlich mit Ihnen spreche, und aufgelegt.{hint}"
            elif e["n"] == 3: txt = f"🛡️ Call Guard: {who} ruft immer wieder an (schon 3× seit {time.strftime('%H:%M', time.localtime(e['t']))}). Ich lege jedes Mal auf und melde mich erst wieder, wenn es länger ruhig war. Schreiben Sie „sperr die Nummer“, dann nehme ich gar nicht mehr ab."
            else: txt = ""
            if txt: threading.Thread(target=lambda: notify.text(txt), daemon=True).start()
    def _hear(self, max_s: float = 20, end_silence: int = 30, language: str = "de") -> str:
        """Eine Aeusserung des Anrufers hoeren (Energie-VAD) und lokal transkribieren."""
        floor = 150.0; buf = []; voiced = 0; silent = 0; started = False; t0 = time.time()
        while self.active and time.time() - t0 < max_s + 5:
            try: fr = self.port.rx.get(timeout=0.5)
            except queue.Empty:
                if not started and time.time() - t0 > max_s: break
                continue
            a = np.frombuffer(fr, dtype=np.int16); e = float(np.sqrt(np.mean(a.astype(np.float32) ** 2))) if len(a) else 0
            if e > max(floor * 3.0, 450): voiced += 1; silent = 0; started = True
            else:
                silent += 1
                if not started: floor = 0.98 * floor + 0.02 * e
            if started: buf.append(fr)
            if started and silent >= end_silence and voiced >= 5: break
            if started and len(buf) > 50 * max_s: break
            if not started and time.time() - t0 > max_s: break
        if not buf: return ""
        from jarvis.voice import stt as STT
        if language != "de":
            audio = np.frombuffer(b"".join(buf), dtype=np.int16).astype(np.float32) / 32768.0
            segments, _ = STT.model("small").transcribe(audio, language=language, beam_size=1, vad_filter=True,
                                                        condition_on_previous_text=False)
            return " ".join(segment.text.strip() for segment in segments)
        return STT.transcribe_phone(b"".join(buf)).strip()
    def guest_talk(self):
        """Vom Chef freigegebene Nummer: Zustimmung zur Aufnahme erfragen (nur bei ausdruecklichem Ja wird aufgezeichnet,
        § 201 StGB), GENAU EINE Frage hoeren, ohne private Daten beantworten, auflegen, Chef informieren."""
        who = getattr(self, "caller", "") or "?"; q = ""; ans = ""; self.rec_ok = False
        try:
            t1 = time.time()
            while self.port.rx.qsize() < 5 and time.time() - t1 < 3: time.sleep(0.05)
            time.sleep(1.2)
            while not self.port.rx.empty(): self.port.rx.get_nowait()
            owner = os.environ.get("OWNER_NAME", "meinem Besitzer")
            # 1) Zustimmung - VOR dem Ja wird NICHTS aufgenommen
            self.port.speak(say_pcm(f"Hallo, hier ist Jarvis, der Assistent von {owner}. Darf ich unser Gespräch aufzeichnen und an {owner} schicken? Bitte sag ja oder nein.")); self.wait_speech_done()
            c = self._hear(max_s=8, end_silence=25); log.info("Gast-Anruf %s Zustimmung: %r", who, c)
            if YES_REC.search(c) and not NO_REC.search(c) and not re.search(r"\b(nein|nö|nee|nicht|kein\w*)\b", c.lower()):
                self.rec_ok = True; self.port.start_rec()
                self.port.speak(say_pcm("Danke. Die Aufnahme läuft ab jetzt. Was möchtest du wissen?"))
            else:
                self.port.speak(say_pcm("Alles klar, ich zeichne nichts auf. Du darfst mir trotzdem eine Frage stellen. Was möchtest du wissen?"))
            self.wait_speech_done()
            # 2) genau eine Frage
            q = self._hear(max_s=25, end_silence=60); log.info("Gast-Anruf %s fragt %r", who, q)
            if q and self.rec_ok and NO_REC.search(q):               # Zustimmung widerrufen -> Aufnahme sofort verwerfen
                self.port.stop_rec(); self.rec_ok = False; self.no_rec = True; log.info("Gast-Anruf %s: Aufnahme widerrufen - verworfen", who)
                self.port.speak(say_pcm("Okay, kein Problem. Ich zeichne nicht auf, die Aufnahme ist gelöscht. Was möchtest du wissen?")); self.wait_speech_done()
                q = self._hear(max_s=20, end_silence=60)
            if not q:
                self.port.speak(say_pcm("Ich hab leider nichts verstanden. Tschüss!")); self.wait_speech_done(); return
            try: ans = httpx.post(f"{CORE}/api/guest_ask", json={"text": q, "caller": who}, headers=TOK(), timeout=60).json().get("reply", "")
            except Exception as e: log.warning("guest_ask: %s", e)
            ans = _short(ans or "Da muss ich leider passen.")
            speak_stream_to(self.port, ans); self.wait_speech_done()
            self.port.speak(say_pcm(f"Ich sag {owner}, dass du angerufen hast. Tschüss!")); self.wait_speech_done(); time.sleep(0.4)
        except Exception as ex: log.warning("Gast-Anruf: %s", ex)
        finally:
            time.sleep(0.3); rec = self.port.stop_rec() if self.port else b""
            self.hang()
            if not getattr(self, "rec_ok", False): rec = b""                # ohne ausdrueckliches Ja: niemals verschicken
            if len(rec) <= SR * 2 * 2: rec = b""
            dur = len(rec) // (SR * 2)
            how = f" Aufnahme ({dur // 60}:{dur % 60:02d} min) kommt direkt darunter." if rec else " Aufnahme: zugestimmt, aber zu kurz." if getattr(self, "rec_ok", False) else (" Der Aufnahme wurde widersprochen, nichts aufgezeichnet." if getattr(self, "no_rec", False) else " Keine Zustimmung zur Aufnahme, nichts aufgezeichnet.")
            msg = f"📞 {who} hat angerufen (einmal freigegeben).{how}" + (f"\nFrage: „{q[:200]}“\nMeine Antwort: „{ans[:300]}“" if q else " Es kam keine verständliche Frage.") + "\nDie Freigabe ist jetzt verbraucht."
            def _send(m=msg, r=rec):
                notify.text(m)
                if r: time.sleep(1.0); _send_call_recording(r, who)
            threading.Thread(target=_send, daemon=True).start()
    def talk(self):
        ep.libRegisterThread("talk"); t0 = time.time()
        while self.port is None and self.active and time.time() - t0 < 5: time.sleep(0.05)
        if self.business: return self.business_talk()
        if self.ringing_done: return self.play_phone_message()
        if self.port is None: return
        if getattr(self, "verify", False): return self.verify_listen()
        if getattr(self, "guard", False): return self.guard_speak()
        if getattr(self, "guest", False): return self.guest_talk()
        try:
            t1 = time.time()                                  # erst sprechen, wenn der Audiopfad zum Anrufer steht (eingehende Pakete) + Puffer
            while self.port.rx.qsize() < 5 and time.time() - t1 < 3: time.sleep(0.05)
            if self.greeting:                                  # ausgehend: erst hoeren, wer rangeht
                kind, _ = self.screen()
                if kind == "mailbox":
                    self.leave_voicemail(say_pcm("Hier ist Jarvis. " + self.greeting)); return
            else: time.sleep(1.5)
            while not self.port.rx.empty(): self.port.rx.get_nowait()
            self.port.speak(say_pcm(self.greeting or self.inbound_greeting())); self.wait_speech_done()
            if self.hangup_after: time.sleep(0.5); self.hang(); return
            floor = 150.0; buf = []; voiced = 0; silent = 0; started = False; last_act = time.time()
            while self.active:
                try: fr = self.port.rx.get(timeout=0.5)
                except queue.Empty: continue
                a = np.frombuffer(fr, dtype=np.int16); e = float(np.sqrt(np.mean(a.astype(np.float32) ** 2))) if len(a) else 0
                if self.port.speaking(): continue
                thr = max(floor * 3.0, 450)
                if e > thr: voiced += 1; silent = 0; started = True; last_act = time.time()
                else:
                    silent += 1
                    if not started: floor = 0.98 * floor + 0.02 * e
                if started: buf.append(fr)
                if started and silent >= 18 and voiced >= 5:           # ~0.4 s Stille nach Sprache
                    pcm = b"".join(buf); buf = []; voiced = 0; silent = 0; started = False
                    text = stt(pcm); log.info("Anrufer sagt %r", text)
                    if not text.strip(): continue
                    if self.greeting and time.time() - t0 < 40:
                        from jarvis.phone import mailbox as MB
                        if MB.is_mailbox(text):                # doch die Mailbox (z. B. kurze Begruessung, dann Ansage)
                            log.info("Mailbox im Gespraech erkannt"); self.leave_voicemail(say_pcm("Hier ist Jarvis. " + self.greeting)); return
                    if re.search(r"(tschüss|auflegen|das war'?s|bis später|danke jarvis|ende)", text.lower()):
                        self.port.speak(say_pcm("Bis später, Chef.")); self.wait_speech_done(); time.sleep(0.4); self.hang(); return
                    q = quick_reply(text)
                    if q: self.port.speak(filler_pcm(q)); log.info("Sofort-Antwort: %r", q)
                    else: self.answer_streamed(text)
                    self.wait_speech_done(barge=True); last_act = time.time()
                    if getattr(self, "barge", None): buf = list(self.barge); voiced = len(buf); silent = 0; started = True; self.barge = []
                elif started and time.time() - last_act > 12: buf = []; voiced = 0; silent = 0; started = False
                if time.time() - last_act > 45 and not started: self.port.speak(say_pcm("Ich lege dann mal auf, Chef.")); self.wait_speech_done(); self.hang(); return
        except Exception as ex: log.exception("Gespraech: %s", ex)
    def wait_speech_done(self, barge=False):
        """Wartet bis Jarvis ausgesprochen hat. barge=True: Dazwischenreden (laut, 80 ms am Stueck) stoppt die Ausgabe; die Frames bleiben als Satzanfang erhalten."""
        self.barge = []; loud = 0; keep = []
        while self.port.speaking() and self.active:              # aufgelegt -> Ausgabe laeuft nie leer, nicht ewig warten
            try: fr = self.port.rx.get(timeout=0.04)
            except queue.Empty: continue
            if not barge: continue
            a = np.frombuffer(fr, dtype=np.int16); e = float(np.sqrt(np.mean(a.astype(np.float32) ** 2))) if len(a) else 0
            if e > 2600: loud += 1; keep.append(fr)
            else: loud = 0; keep = []
            if loud >= 4: self.port.stop_speaking(); self.barge = keep; log.info("Dazwischengeredet - Ausgabe gestoppt"); return
        time.sleep(0.25)
        while not self.port.rx.empty(): self.port.rx.get_nowait()

class Acc(pj.Account):
    def onRegState(self, prm): i = self.getInfo(); log.info("Registrierung: %s %s", i.regStatus, i.regStatusText)
    def onIncomingCall(self, prm):
        c = Call(self, prm.callId); ci = c.getInfo(); caller = re.sub(r"[^0-9+]", "", ci.remoteUri.split("@")[0]) or ci.remoteUri
        log.info("Eingehender Anruf von %s", ci.remoteUri); CALLS.append(c)
        from jarvis.core import state as _st
        if time.time() < float(_st.get("verify_until", 0) or 0):          # Bestaetigungsmodus (z. B. WhatsApp-Anruf mit Code): annehmen, zuhoeren, Code an den Chef
            log.info("Bestaetigungsmodus: nehme Anruf an"); c.verify = True; op = pj.CallOpParam(); op.statusCode = 200; c.answer(op); return
        digits = re.sub(r"\D", "", caller)
        if len(digits) >= 6 and digits[-9:] in (_st.get("call_block", {}) or {}):   # gesperrt: nicht abnehmen, nicht melden
            log.info("Gesperrte Nummer %s abgewiesen", caller)
            try: op = pj.CallOpParam(); op.statusCode = 603; c.hangup(op)
            except Exception as ex: log.warning("Sperre: %s", ex)
            return
        passes = _st.get("guard_pass", {}) or {}
        if len(digits) >= 6 and digits[-9:] in passes and time.time() < float(passes[digits[-9:]]):   # einmal freigegeben -> eine Frage
            passes.pop(digits[-9:], None); _st.put("guard_pass", passes)
            log.info("Gast-Anruf (einmal freigegeben) von %s", caller); c.guest = True; c.caller = caller
            op = pj.CallOpParam(); op.statusCode = 200; c.answer(op); return
        from jarvis.phone import voicemail as _vm
        if _vm.take_test():                                                # Chef testet den Anrufbeantworter (einmalig)
            log.info("Anrufbeantworter-Test: behandle Anruf wie fremd"); c.guard = True; c.vm_test = True; c.caller = caller if len(digits) >= 6 else ""
            op = pj.CallOpParam(); op.statusCode = 200; c.answer(op); return
        if not ALLOW or len(digits) < 6 or not any(caller.endswith(a[-9:]) for a in ALLOW):       # fremd, unbekannt oder unterdrueckt
            log.warning("Call Guard: fremder Anruf von %s", caller); c.guard = True; c.caller = caller if len(digits) >= 6 else ""
            op = pj.CallOpParam(); op.statusCode = 200; c.answer(op); return
        if not ALLOW: threading.Thread(target=lambda: notify.text(f"📞 Jarvis wurde angerufen von {caller}"), daemon=True).start()
        op = pj.CallOpParam(); op.statusCode = 200; c.answer(op)

ep = pj.Endpoint(); acc = None; CALLS: list = []
MESSAGE_LOCK = threading.Lock()
def start():
    global acc
    ep.libCreate(); c = pj.EpConfig(); c.logConfig.level = 3; c.uaConfig.userAgent = "Jarvis"; c.uaConfig.threadCnt = 1; ep.libInit(c)
    ep.audDevManager().setNullDev()
    t = pj.TransportConfig(); t.port = 5090; ep.transportCreate(pj.PJSIP_TRANSPORT_UDP, t); ep.libStart()
    for ci in ep.codecEnum2():
        pr = {"G722/16000/1": 255, "PCMA/8000/1": 200, "PCMU/8000/1": 190}.get(ci.codecId, 0); ep.codecSetPriority(ci.codecId, pr)
    ac = pj.AccountConfig(); ac.idUri = f"sip:{USER}@{REG}"; ac.regConfig.registrarUri = f"sip:{REG}:5060"; ac.regConfig.timeoutSec = 120; ac.regConfig.retryIntervalSec = 20
    ac.sipConfig.authCreds.append(pj.AuthCredInfo("digest", "*", USER, 0, PASSWORD)); ac.mediaConfig.srtpUse = pj.PJMEDIA_SRTP_DISABLED
    acc = Acc(); acc.create(ac)

def _owner_call():
    """Laufendes Gespraech mit dem Chef (nicht Call Guard, nicht Bestaetigungsanruf)."""
    for c in CALLS:
        try:
            if c.active and c.port and not c.ringing_done and not getattr(c, "guard", False) and not getattr(c, "verify", False): return c
        except Exception: pass
    return None

def _message_audio(message: str) -> bytes:
    owner = os.environ.get("OWNER_NAME")
    sender = f"von {owner}" if owner else "von meinem Besitzer"
    return _speech_pcm(f"Hallo, hier ist Jarvis, ein digitaler Assistent. Eine Nachricht {sender}: „{message}“")

def _speech_pcm(text: str, *, language: str | None = None) -> bytes:
    from jarvis.voice import tts

    async def render():
        pcm = bytearray()
        stream = tts.google_stream(text, language=language) if language else tts.edge_stream(text)
        async for chunk in stream:
            pcm.extend(chunk)
            if len(pcm) > 24000 * 2 * 45:
                raise ValueError("Ansage zu lang")
        return pcm

    pcm = asyncio.run(asyncio.wait_for(render(), 10))
    audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    if not audio.size or not audio.any():
        raise ValueError("Leere Ansage")
    gain = min(max(TARGET_RMS / float(np.sqrt(np.mean(audio ** 2))), 0.4), 4.0)
    wideband, _ = _to16(audio * gain)
    return _softclip(wideband).astype(np.int16).tobytes()

def _start_phone_message(contact: str, message: str) -> str:
    number, problem = phone_messages.target(contact, message)
    if problem:
        return problem
    if not MESSAGE_LOCK.acquire(blocking=False):
        return "busy"
    try:
        if acc is None or not acc.getInfo().regIsActive:
            return "unavailable"
        if any(c.isActive() for c in list(CALLS)):
            return "busy"
        try:
            audio = _message_audio(message)
        except Exception as error:
            log.warning("Telefonansage fehlgeschlagen: %s", type(error).__name__)
            return "audio"
        if any(c.isActive() for c in list(CALLS)):
            return "busy"
        return _dial(number, Call(acc, message_pcm=audio))
    finally:
        MESSAGE_LOCK.release()

def _dial(number, call):
    CALLS.append(call)
    try:
        call.makeCall(f"sip:{number}@{REG}", pj.CallOpParam(True))
    except pj.Error:
        if call in CALLS:
            CALLS.remove(call)
        return "dial"
    threading.Thread(target=call.limit_ringing, daemon=True).start()
    return ""

def _start_business(plan):
    plan = business_calls.fields(plan)
    if not business_calls.verified_tariff(plan["country"]):
        return "tariff"
    if not MESSAGE_LOCK.acquire(blocking=False):
        return "busy"
    try:
        if acc is None or not acc.getInfo().regIsActive:
            return "unavailable"
        if any(c.isActive() for c in list(CALLS)):
            return "busy"
        return _dial(plan["phone"], Call(acc, business=Dialog(plan)))
    finally:
        MESSAGE_LOCK.release()

class H(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path == "/call_message":
            self.post_phone_message()
            return
        if self.path in {"/business_call", "/business_reply"}:
            self.post_business()
            return
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}"); ep.libRegisterThread("http")
        if self.path == "/call":
            num = re.sub(r"[^0-9+]", "", d["number"]); c = Call(acc, greeting=d.get("message"), hangup_after=d.get("hangup_after", False)); CALLS.append(c)
            op = pj.CallOpParam(True); c.makeCall(f"sip:{num}@{REG}", op); out = {"ok": True}
        elif self.path == "/status": out = {"reg": acc.getInfo().regStatusText, "calls": len([c for c in CALLS if c.active]), "owner_call": bool(_owner_call())}
        elif self.path == "/say":                       # waehrend des Gespraechs mit dem Chef etwas sagen (z. B. zu einem WhatsApp-Bild)
            c = _owner_call()
            if c and c.port and d.get("text"):
                try:
                    t0 = time.time()
                    while c.port.speaking() and time.time() - t0 < 15: time.sleep(0.1)
                    speak_stream_to(c.port, d["text"]); out = {"ok": True}
                except Exception as e: out = {"ok": False, "error": str(e)[:100]}
            else: out = {"ok": False, "error": "kein Gespraech"}
        else: out = {"ok": False}
        self.send_json(200, out)
    def post_phone_message(self):
        data = self.read_authorized_json()
        if data is None:
            return
        contact, message = data.get("contact"), data.get("message")
        if not isinstance(contact, str) or not isinstance(message, str):
            self.send_json(400, {"ok": False})
            return
        ep.libRegisterThread("http-message")
        problem = _start_phone_message(contact, message)
        self.send_json(200, {"ok": not problem, "error": problem})
    def post_business(self):
        data = self.read_authorized_json()
        if data is None:
            return
        if self.path == "/business_call":
            ep.libRegisterThread("http-business")
            try:
                error = _start_business(data)
            except ValueError:
                self.send_json(400, {"ok": False})
                return
            self.send_json(200, {"ok": not error, "error": error})
            return
        action, pin, text = (data.get(key) for key in ("action", "pin", "text"))
        if not all(isinstance(value, str) for value in (action, pin, text)):
            self.send_json(400, {"ok": False})
            return
        ok = any(c.business and c.active and c.business.answer(action, pin, text[:350]) for c in list(CALLS))
        self.send_json(200, {"ok": ok})
    def read_authorized_json(self):
        token = os.environ.get("INTERNAL_TOKEN", "")
        supplied = self.headers.get("Authorization", "").encode()
        if not token or not hmac.compare_digest(supplied, f"Bearer {token}".encode()):
            self.send_json(401, {"ok": False})
            return None
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 4096:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
            return data
        except ValueError:
            self.send_json(400, {"ok": False})
            return None
    def send_json(self, status, out):
        b = json.dumps(out).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if self.path in {"/call_message", "/business_call", "/business_reply"}:
            self.send_json(405, {"ok": False})
            return
        self.do_POST()
    def log_message(self, *a): pass
if __name__ == "__main__":
    def _warm():
        try:
            from jarvis.voice import stt as S
            z = np.zeros(16000, dtype=np.int16).tobytes(); S.model("base"); S.model("small"); S.transcribe_hybrid(z); log.info("STT-Modelle warm")
        except Exception as e: log.warning("warm: %s", e)
    threading.Thread(target=_warm, daemon=True).start()
    threading.Thread(target=lambda: (time.sleep(20), warm_fillers()), daemon=True).start()
    start(); log.info("Telefon bereit"); http.server.ThreadingHTTPServer(("127.0.0.1", 8081), H).serve_forever()
