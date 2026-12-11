"""Mailbox/Anrufbeantworter bei ausgehenden Anrufen erkennen und auf den Piepton warten.

Ablauf am Telefon (sip_agent): nach dem Abheben erst zuhoeren (screen). Kurzes "Hallo?" oder Stille = Mensch.
Lange Ansage mit typischen Saetzen oder ein Piepton = Mailbox -> auf den Ton warten, dann kurz aufsprechen
(Anruf beim Chef, Nachricht an Kontakt) bzw. auflegen und melden (Betrieb). Reine Signalverarbeitung, ohne KI."""
import re

import numpy as np

SR = 16000
FRAME = 320                                     # 20 ms

MAILBOX = re.compile(
    r"nach dem (signal|piep|ton|tonsignal|signalton|piepton)|nach dem (kurzen |langen )?(ton|signal)"
    r"|(ihre|eine) nachricht (nach|auf|hinterlassen|sprechen)|nachricht hinterlassen|hinterlassen sie"
    r"|sprechen sie (jetzt |bitte )?(ihre nachricht|nach dem)|mailbox|anrufbeantworter|sprachbox|voicebox|sprachnachricht"
    r"|(ist|sind) (zur ?zeit|derzeit|momentan|gerade|leider)?\s*(nicht|nicht persönlich) (erreichbar|zu erreichen)"
    r"|teilnehmer (ist )?(zur ?zeit |derzeit |momentan )?(nicht|leider nicht) erreichbar|der gewünschte (gesprächspartner|teilnehmer)"
    r"|außerhalb (unserer|der) (öffnungs|geschäfts)zeiten|unsere (öffnungs|geschäfts)zeiten sind"
    r"|leave (a|your) message|after the (tone|beep)|not available|voicemail|is unavailable", re.I)


def is_mailbox(text: str) -> bool:
    return bool(text) and bool(MAILBOX.search(text.lower()))


def classify(speech_s: float, text: str, beep: bool = False) -> str:
    """Ergebnis des ersten Zuhoerens: 'mailbox' oder 'human'. Stille (speech_s == 0) gilt als Mensch, der wartet."""
    if beep or is_mailbox(text):
        return "mailbox"
    if speech_s >= 6.0 and len((text or "").split()) >= 12:   # sehr lange Ansage ohne bekannte Saetze (Bandansage)
        return "mailbox"
    return "human"


def rms(frame: bytes) -> float:
    a = np.frombuffer(frame, dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(a ** 2))) if a.size else 0.0


class BeepDetector:
    """Erkennt einen reinen Ton (Piep): fast die ganze Energie in einem schmalen Frequenzband 300-3000 Hz,
    gleichbleibende Frequenz, mindestens ~120 ms. feed() liefert True, sobald der Ton vorbei ist (danach aufsprechen)."""
    MIN_FRAMES = 6

    def __init__(self):
        self.run = 0; self.freq = None; self.seen = False
        self._win = np.hanning(FRAME * 2).astype(np.float32); self._prev = np.zeros(FRAME, np.float32)

    def tone(self, frame: bytes):
        a = np.frombuffer(frame, dtype=np.int16).astype(np.float32)
        if a.size != FRAME:
            a = np.resize(a, FRAME)
        x = np.concatenate([self._prev, a]); self._prev = a          # 40-ms-Fenster -> 25 Hz Aufloesung
        if float(np.sqrt(np.mean(a ** 2))) < 200:
            return None
        p = np.abs(np.fft.rfft(x * self._win)) ** 2
        k = int(np.argmax(p[1:])) + 1
        f = k * SR / len(x)
        if not 300 <= f <= 3000 or 400 <= f <= 450:      # 425 Hz = Frei-/Besetztzeichen, kein Mailbox-Piep
            return None
        band = p[max(1, k - 2):k + 3].sum()
        return f if band / (p[1:].sum() + 1e-9) >= 0.7 else None

    def feed(self, frame: bytes) -> bool:
        f = self.tone(frame)
        if f is not None and (self.freq is None or abs(f - self.freq) <= 60):
            self.run += 1; self.freq = f if self.freq is None else self.freq
            if self.run >= self.MIN_FRAMES:
                self.seen = True
            return False
        done = self.seen                     # Ton war lang genug und ist jetzt vorbei
        self.run = 0; self.freq = None
        if f is not None:                    # anderer Ton direkt danach: neu zaehlen
            self.run = 1; self.freq = f
        return done


def wait_ready(next_frame, alive, timeout: float = 25.0, quiet_s: float = 2.5) -> str:
    """Nach erkannter Mailbox: warten bis aufgesprochen werden kann.
    'beep' = Piepton vorbei; 'quiet' = nach der Ansage quiet_s Stille (manche Mailboxen piepen nicht); 'timeout'.
    next_frame(timeout) liefert 20-ms-Rahmen oder None."""
    det = BeepDetector(); quiet = 0; need = int(quiet_s * 1000 / 20); waited = 0.0
    while alive() and waited < timeout:
        fr = next_frame(0.5)
        if fr is None:
            waited += 0.5; continue
        waited += 0.02
        if det.feed(fr):
            return "beep"
        quiet = quiet + 1 if rms(fr) < 300 else 0
        if quiet >= need:
            return "quiet"
    return "timeout"
