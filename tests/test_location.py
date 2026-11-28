"""Standort (OwnTracks): Heimweg-Schaetzung, Orte, Erinnerungen an Orten - simuliert, ohne Netz."""
import tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state, router as R
from jarvis.integrations import location as L, presence as P

class Loc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
    def tearDown(self): state.F = self.old; self.tmp.cleanup()

    def test_heimweg(self):
        L.handle({"_type": "waypoint", "desc": "Zuhause", "lat": 48.000, "lon": 11.700, "rad": 80})
        now = int(time.time())
        with mock.patch.object(P, "is_home", return_value=False):
            L.handle({"_type": "location", "lat": 48.030, "lon": 11.700, "tst": now - 600, "acc": 20})   # 3,3 km weg
            L.handle({"_type": "location", "lat": 48.015, "lon": 11.700, "tst": now, "acc": 20})         # 1,7 km weg, naeher
            d, mins = L.eta_home()
            self.assertAlmostEqual(d, 1668, delta=30); self.assertTrue(5 <= mins <= 15, mins)
            self.assertIn("Minuten zu Hause", L.describe("eta"))

    def test_erinnerung_am_ort(self):
        self.assertIn("Edeka", R.route("erinner mich wenn ich beim edeka bin an milch", "whatsapp"))
        with mock.patch("jarvis.core.notify.text") as nt:
            L.handle({"_type": "transition", "event": "enter", "desc": "Edeka"})
            nt.assert_called_once(); self.assertIn("milch", nt.call_args[0][0].lower())
            L.handle({"_type": "transition", "event": "leave", "desc": "Edeka"})
            L.handle({"_type": "transition", "event": "enter", "desc": "Edeka"})
            self.assertEqual(nt.call_count, 1)                                   # nur einmal

    def test_ohne_daten(self):
        self.assertIn("nicht", L.describe())

if __name__ == "__main__": unittest.main()
