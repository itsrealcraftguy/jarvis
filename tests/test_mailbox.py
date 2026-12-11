import unittest

import numpy as np

from jarvis.phone import mailbox as mb


def frames(sig):
    s = np.clip(sig, -32768, 32767).astype(np.int16)
    return [s[i:i + mb.FRAME].tobytes() for i in range(0, len(s) - mb.FRAME + 1, mb.FRAME)]


def tone(f, sec, amp=8000):
    t = np.arange(int(mb.SR * sec)) / mb.SR
    return amp * np.sin(2 * np.pi * f * t)


def voice(sec, f0=140, amp=5000, seed=1):
    """Sprachaehnlich: viele Obertoene mit wechselnder Grundfrequenz + Rauschen."""
    rng = np.random.default_rng(seed); t = np.arange(int(mb.SR * sec)) / mb.SR
    f = f0 * (1 + 0.15 * np.sin(2 * np.pi * 3 * t))
    ph = 2 * np.pi * np.cumsum(f) / mb.SR
    s = sum((1 / k) * np.sin(k * ph) for k in range(1, 20))
    return amp * s / 3 + rng.normal(0, 600, t.size)


class TextTest(unittest.TestCase):
    def test_mailbox_phrases(self):
        for t in ["Sprechen Sie Ihre Nachricht nach dem Tonsignal.",
                  "Der Teilnehmer ist zurzeit nicht erreichbar.",
                  "Hallo, hier ist die Mailbox von 0174 …",
                  "Bitte hinterlassen Sie eine Nachricht nach dem Signalton.",
                  "Sie rufen außerhalb unserer Öffnungszeiten an.",
                  "The person you are calling is not available, please leave a message after the tone."]:
            self.assertTrue(mb.is_mailbox(t), t)

    def test_humans(self):
        for t in ["Hallo?", "Ja, hier ist Max.", "Pizzeria Roma, guten Tag, was kann ich für Sie tun?",
                  "Hallo, wer ist da?", ""]:
            self.assertFalse(mb.is_mailbox(t), t)

    def test_classify(self):
        self.assertEqual(mb.classify(0, ""), "human")
        self.assertEqual(mb.classify(1.2, "Hallo?"), "human")
        self.assertEqual(mb.classify(3.0, "Sprechen Sie nach dem Signalton"), "mailbox")
        self.assertEqual(mb.classify(1.0, "", beep=True), "mailbox")
        self.assertEqual(mb.classify(7.0, " ".join(["wort"] * 15)), "mailbox")


class BeepTest(unittest.TestCase):
    def run_det(self, sig):
        d = mb.BeepDetector()
        return any(d.feed(f) for f in frames(sig))

    def test_beep_detected_after_end(self):
        sig = np.concatenate([voice(1.5), np.zeros(4000), tone(1000, 0.4), np.zeros(4000)])
        self.assertTrue(self.run_det(sig))

    def test_beep_other_freqs(self):
        for f in (500, 850, 1400, 2100):
            self.assertTrue(self.run_det(np.concatenate([tone(f, 0.3), np.zeros(3200)])), f)

    def test_voice_and_short_click_no_beep(self):
        self.assertFalse(self.run_det(np.concatenate([voice(3, seed=2), np.zeros(4000)])))
        self.assertFalse(self.run_det(np.concatenate([voice(2, f0=220, seed=3), np.zeros(4000)])))
        self.assertFalse(self.run_det(np.concatenate([tone(1000, 0.06), np.zeros(4000)])))   # 60 ms Klick
        self.assertFalse(self.run_det(np.random.default_rng(4).normal(0, 3000, mb.SR * 2)))
        ring = np.concatenate([tone(425, 1.0), np.zeros(mb.SR * 4), tone(425, 1.0), np.zeros(mb.SR)])
        self.assertFalse(self.run_det(ring))                                        # Freizeichen ist kein Piep

    def test_wait_ready(self):
        fs = frames(np.concatenate([voice(1.0), tone(1000, 0.3), np.zeros(1600)]))
        it = iter(fs)
        self.assertEqual(mb.wait_ready(lambda t: next(it, None), lambda: True, timeout=5), "beep")
        fs = frames(np.concatenate([voice(1.0), np.zeros(mb.SR * 3)]))
        it = iter(fs)
        self.assertEqual(mb.wait_ready(lambda t: next(it, None), lambda: True, timeout=8), "quiet")


if __name__ == "__main__":
    unittest.main()
