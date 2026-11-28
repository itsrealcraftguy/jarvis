"""Tests fuer Anwesenheit, Ortserinnerungen, Weckanruf, Strom (ohne Netz).
Aufruf auf der VM:  cd /opt/jarvis && PYTHONPATH=. .venv/bin/python -m unittest tests.test_home -v
"""
import asyncio, datetime as dt, os, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state
from jarvis.integrations import presence as P, wakecall as W, energy as E


class TempState(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(); self._old = state.F
        state.F = Path(self._tmp.name) / "state.json"
        self._env = mock.patch.dict(os.environ, {"PRESENCE_HOST": "handy.test"}); self._env.start()
    def tearDown(self):
        self._env.stop(); state.F = self._old; self._tmp.cleanup()


class PresenceTests(TempState):
    def run_poll(self, seen):
        with mock.patch.object(P, "_seen_now", return_value=seen): asyncio.run(P.poll())

    def test_erster_lauf_meldet_nichts(self):
        with mock.patch("jarvis.core.notify.text") as nt:
            self.run_poll(True); nt.assert_not_called()
        self.assertTrue(P.is_home())

    def test_heimkommen_mit_erinnerung(self):
        self.run_poll(True)
        state.put("presence", {"home": False, "since": time.time() - 600, "last_seen": time.time() - 600, "since_known": True})
        P.add_place_reminder("home", "den Müll rausbringen")
        with mock.patch("jarvis.core.notify.text") as nt:
            self.run_poll(True)
            nt.assert_called_once(); self.assertIn("Müll", nt.call_args[0][0])
        self.assertTrue(P.is_home()); self.assertEqual(P.list_place_reminders(), [])

    def test_weg_erst_nach_wartezeit(self):
        self.run_poll(True)
        P.add_place_reminder("leave", "mein Ladekabel")
        with mock.patch("jarvis.core.notify.text") as nt:
            self.run_poll(False); self.assertTrue(P.is_home()); nt.assert_not_called()     # kurz nicht gesehen: noch da
            p = state.get("presence"); p["last_seen"] = time.time() - (P.ABSENT_MIN + 1) * 60; state.put("presence", p)
            self.run_poll(False); self.assertFalse(P.is_home())
            nt.assert_called_once(); self.assertIn("dein Ladekabel", nt.call_args[0][0])

    def test_umformulieren(self):
        self.assertEqual(P._you("dass ich Mama anrufe"), "Mama anrufen")
        self.assertEqual(P._you("meine Schlüssel"), "deine Schlüssel")


class WakeCallTests(unittest.TestCase):
    def test_zeiten(self):
        tom = dt.date.today() + dt.timedelta(days=1)
        w = W.parse("ruf mich morgen um halb sieben an"); self.assertEqual((w.date(), w.hour, w.minute), (tom, 6, 30))
        w = W.parse("weck mich morgen um viertel nach sechs per telefon"); self.assertEqual((w.hour, w.minute), (6, 15))
        w = W.parse("ruf mich morgen um sieben an"); self.assertEqual((w.hour, w.minute), (7, 0))

    def test_kein_anruf_gemeint(self):
        for t in ("weck mich um 7", "ruf mich an", "ruf Max an", "erinner mich um 7"):
            self.assertIsNone(W.parse(t), t)


class EnergyTests(TempState):
    def test_jetzt_und_heute(self):
        with mock.patch.dict(os.environ, {"SHELLY_EM_URL": "http://shelly.test"}), mock.patch.object(E, "now_w", return_value=3100.0), mock.patch.object(E, "total_kwh", return_value=105.5):
            state.put("energy_days", {dt.date.today().isoformat(): 100.0, (dt.date.today() - dt.timedelta(days=1)).isoformat(): 90.0})
            self.assertIn("3100 Watt", E.describe("now")); self.assertIn("ziemlich viel", E.describe("now"))
            d = E.describe("today"); self.assertIn("5,5 Kilowattstunden", d); self.assertIn("gestern waren es 10,0", d)


if __name__ == "__main__":
    unittest.main()
