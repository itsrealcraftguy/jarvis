"""Modi & Rechte, Stimmprofile (ohne Modell: Profile mit Zufallsvektoren)."""
import json, tempfile, unittest
from pathlib import Path
import numpy as np
from unittest import mock

class Access(unittest.TestCase):
    def test_decide(self):
        from jarvis.core.access import decide
        self.assertEqual(decide("was steht morgen im kalender", "familie"), "deny")
        self.assertEqual(decide("schreib papa dass ich später komme", "familie"), "deny")
        self.assertEqual(decide("wo bin ich gerade", "gast"), "deny")
        self.assertEqual(decide("mach das licht im wohnzimmer an", "familie"), "local")
        self.assertEqual(decide("mach das licht an", "gast"), "guest_ai")
        self.assertEqual(decide("wie wird das wetter", "gast"), "local")
        self.assertEqual(decide("schreib mir ein gedicht über katzen", "familie"), "guest_ai")
        self.assertEqual(decide("was steht morgen im kalender", "boss"), "all")

class VoiceProfiles(unittest.TestCase):
    def setUp(self):
        from jarvis.voice import voiceid as V
        self.V = V; self.tmp = tempfile.TemporaryDirectory(); self.p = mock.patch.object(V, "PROF", Path(self.tmp.name) / "p.json"); self.p.start()
        rng = np.random.default_rng(1); self.boss = rng.normal(size=256); self.sis = rng.normal(size=256)
    def tearDown(self): self.p.stop(); self.tmp.cleanup()
    def _e(self, base, noise=0.3):
        v = base + np.random.default_rng().normal(size=256) * noise * np.linalg.norm(base) / 16; return v / np.linalg.norm(v)
    def test_learn_and_identify(self):
        V = self.V
        from jarvis.core import state
        st = {}
        with mock.patch.object(state, "get", side_effect=lambda k, d=None: st.get(k, d)), mock.patch.object(state, "put", side_effect=lambda k, v: st.__setitem__(k, v)):
          with mock.patch.object(V, "embed", side_effect=lambda pcm: self._e(self.sis)):
            self.assertTrue(V.identify(b"x", trusted=True).get("no_profile")); self.assertFalse(V.people())   # ohne Ansage wird nichts gelernt
          V.start_learning()
          with mock.patch.object(V, "embed", side_effect=lambda pcm: self._e(self.boss)):
            rs = [V.identify(b"x", trusted=True) for _ in range(V.BOSS_MIN)]
            self.assertTrue(rs[-1].get("learned_now")); self.assertFalse(V.learning_active())
            self.assertTrue(V.boss_ready()); self.assertEqual(V.identify(b"x")["role"], "boss")
        with mock.patch.object(V, "embed", side_effect=lambda pcm: self._e(self.sis)):
            self.assertEqual(V.identify(b"x")["role"], "gast")
            V.remember_unknown(b"x"); self.assertTrue(V.enroll_last_unknown("lena"))
            r = V.identify(b"x"); self.assertEqual((r["name"], r["role"]), ("lena", "familie"))
        self.assertTrue(V.forget("lena")); self.assertNotIn("lena", V.people())

if __name__ == "__main__": unittest.main()
