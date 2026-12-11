import unittest
from unittest.mock import MagicMock

from jarvis.core import state
from jarvis.integrations import flights as F


def client(ac):
    c = MagicMock(); r = MagicMock(); r.json.return_value = {"ac": ac}; c.get.return_value = r; return c


class FlightTest(unittest.TestCase):
    def setUp(self): state.put("flights", {})

    def test_callsign(self):
        self.assertEqual(F.callsign("LH 1234"), ("DLH1234", "LH 1234"))
        self.assertEqual(F.callsign("lh0400"), ("DLH400", "LH 0400"))
        self.assertEqual(F.callsign("DLH9MT"), ("DLH9MT", "DLH9MT"))
        self.assertEqual(F.callsign("EZY34MQ"), ("EZY34MQ", "EZY34MQ"))
        self.assertIsNone(F.callsign("ZZ 12"))

    def test_lookup_and_describe(self):
        s = F.lookup("DLH400", client([{"flight": "DLH400  ", "alt_baro": 36000, "gs": 480, "track": 300, "baro_rate": 0, "t": "A359", "hex": "3c1234"}]))
        self.assertTrue(s["air"]); self.assertEqual(s["alt_m"], 10973); self.assertEqual(s["kmh"], 889)
        txt = F.describe("LH 400", s); self.assertIn("10.973 m Höhe, 889 km/h", txt); self.assertIn("Nordwesten", txt)
        g = F.lookup("DLH400", client([{"flight": "DLH400", "alt_baro": "ground", "gs": 5}]))
        self.assertFalse(g["air"])
        self.assertIsNone(F.lookup("DLH400", client([])))

    def test_takeoff_and_landing(self):
        state.put("flights", {"DLH400": {"label": "LH 400", "since": __import__("time").time(), "state": "ground"}})
        out = F.check(client([{"flight": "DLH400", "alt_baro": 5000, "gs": 250, "baro_rate": 2000, "hex": "a"}]))
        self.assertTrue(out[0].startswith("🛫")); self.assertIn("Steigflug", out[0])
        self.assertEqual(F.check(client([{"flight": "DLH400", "alt_baro": 30000, "gs": 450, "hex": "a"}])), [])
        F.check(client([{"flight": "DLH400", "alt_baro": 2000, "gs": 160, "baro_rate": -800, "hex": "a"}]))
        out = F.check(client([]))                                # nach tiefem Anflug verschwunden = gelandet
        self.assertTrue(out[0].startswith("🛬")); self.assertEqual(state.get("flights"), {})

    def test_handle(self):
        self.assertIn("verfolge gerade keinen", F.handle("welche flüge verfolgst du"))
        self.assertIsNone(F.handle("mach das licht an"))
        self.assertIn("verstehe ich nicht", F.handle("wo ist flug zz 1"))


if __name__ == "__main__":
    unittest.main()
