"""Tests fuer die Gespraechs-Ablaeufe (ohne Netz, ohne echtes Senden).
Aufruf auf der VM:  cd /opt/jarvis && PYTHONPATH=. .venv/bin/python -m unittest tests.test_flows -v
"""
import datetime as dt, json, tempfile, time, unittest
from pathlib import Path
from unittest import mock

from jarvis.core import confirm, state, router
from jarvis.integrations import whatsapp as W, schedule
from jarvis.core import brain_graph


def reset_confirm():
    confirm._pending.update(fn=None, until=0, desc="", meta=None)


class TempState(unittest.TestCase):
    """state.json in eine Wegwerf-Datei umleiten, damit Tests nie den echten Zustand anfassen."""
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(); self._old = state.F
        state.F = Path(self._tmp.name) / "state.json"; reset_confirm()
    def tearDown(self):
        state.F = self._old; self._tmp.cleanup(); reset_confirm()


class ConfirmTests(TempState):
    def test_ja_fuehrt_aus(self):
        calls = []
        confirm.request("Test.", lambda: calls.append(1) or "Erledigt.")
        self.assertEqual(confirm.handle("Ja!"), "Erledigt.")
        self.assertEqual(calls, [1])
        self.assertIsNone(confirm.handle("ja"))          # zweites Ja tut nichts mehr

    def test_umgangssprachlich(self):
        for word in ("jo", "passt", "mach mal", "okay"):
            calls = []
            confirm.request("Test.", lambda: calls.append(1) or "ok")
            confirm.handle(word); self.assertEqual(calls, [1], word)

    def test_nein_bricht_ab(self):
        calls = []
        confirm.request("Test.", lambda: calls.append(1))
        self.assertEqual(confirm.handle("nein"), "Abgebrochen, Boss.")
        self.assertEqual(calls, [])

    def test_abgelaufen(self):
        calls = []
        confirm.request("Test.", lambda: calls.append(1), ttl=-1)
        self.assertIn("abgelaufen", confirm.handle("ja"))
        self.assertEqual(calls, [])

    def test_whatsapp_ne_dann_gar_nicht(self):
        sent = []
        confirm.request("WhatsApp an Max: „Hi“.", lambda: sent.append(1), meta={"kind": "wa", "name": "Max"})
        self.assertIn("schreib lieber", confirm.handle("ne"))
        self.assertEqual(confirm.handle("gar nicht"), "Alles klar, Boss, ich schreibe nichts.")
        self.assertEqual(sent, [])


class WhatsAppEditTests(TempState):
    def _propose(self):
        confirm.request("WhatsApp an Max: „Hi“.", lambda: "alt gesendet", meta={"kind": "wa", "name": "Max"})

    def test_schreib_lieber_ersetzt_text(self):
        self._propose()
        with mock.patch.object(W, "resolve_name", return_value=("Max", "4900@s.whatsapp.net")), mock.patch.object(W, "send", return_value="Gesendet, Boss.") as snd:
            self.assertEqual(W.edit_pending("schreib lieber: Bin gleich da"), "Gesendet, Boss.")
            snd.assert_called_once_with("4900@s.whatsapp.net", "Bin gleich da")
        self.assertIsNone(confirm._pending["fn"])

    def test_nach_ne_noch_aenderbar(self):
        self._propose(); confirm.handle("ne")
        with mock.patch.object(W, "resolve_name", return_value=("Max", "x")), mock.patch.object(W, "send", return_value="Gesendet, Boss.") as snd:
            W.edit_pending("lieber Komme später")
            snd.assert_called_once_with("x", "Komme später")

    def test_ohne_vorschlag_nichts(self):
        with mock.patch.object(W, "send") as snd:
            self.assertIsNone(W.edit_pending("schreib lieber hallo"))
            snd.assert_not_called()

    def test_already_greeted(self):
        today = dt.date.today()
        self.assertFalse(W.already_greeted("Max", today))
        with mock.patch.object(W, "_name_of", return_value="Max Mustermann"):
            state.put("wa_sent", [{"t": time.time(), "to": "4900@s.whatsapp.net", "text": "Alles Gute zum Geburtstag!"}])
            self.assertTrue(W.already_greeted("Max", today))
            self.assertFalse(W.already_greeted("Lena", today))
            state.put("wa_sent", [{"t": time.time(), "to": "4900@s.whatsapp.net", "text": "Bis morgen"}])
            self.assertFalse(W.already_greeted("Max", today))     # keine Gratulation


class ContactTests(unittest.TestCase):
    def test_kanal_und_lid_doppel_raus(self):
        m = [{"id": "4900@s.whatsapp.net", "name": "Max"}, {"id": "1203@newsletter", "name": "Hey Max"}, {"id": "1643@lid", "notify": "Max"}]
        with mock.patch.object(W, "status", return_value={"connected": True}), mock.patch.object(W, "contacts", return_value=m):
            self.assertEqual(W.resolve_name("Max"), ("Max", "4900@s.whatsapp.net"))

    def test_nummer_zeigt_namen(self):
        m = [{"id": "15550100000@s.whatsapp.net", "name": "Max"}]
        with mock.patch.object(W, "status", return_value={"connected": True}), mock.patch.object(W, "contacts", return_value=m):
            self.assertEqual(W.resolve_name("+1 555 0100000")[0], "Max")


class ScheduleTests(unittest.TestCase):
    def test_termin_mit_uhrzeit(self):
        title, when, allday = schedule.parse_new_event("stell mir nen Termin Zahnarzt um 14 Uhr morgen")
        self.assertFalse(allday)
        self.assertEqual((when.hour, when.minute), (14, 0))
        self.assertEqual(when.date(), dt.date.today() + dt.timedelta(days=1))
        self.assertIn("zahnarzt", title.lower())

    def test_ganztaegig(self):
        title, day, allday = schedule.parse_new_event("schreib Samstag Max Geburtstag in den Kalender")
        self.assertTrue(allday)
        self.assertEqual(day.weekday(), 5)
        self.assertIn("geburtstag", title.lower())


class RouterTests(unittest.TestCase):
    def test_tippfehler(self):
        self.assertEqual(router.fix_typos("was steht moprgen im kalnder an"), "was steht morgen im kalender an")

    def test_licht(self):
        r = router.route("mach das licht im wohnzimmer an", "telegram")
        self.assertEqual(r[:2], ("light", "on"))

    def test_pc_befehle_nicht_von_telegram(self):
        r = router.route("schreib lieber hallo", "telegram")
        self.assertFalse(isinstance(r, tuple) and r and r[0] == "pc", r)


class ChatFormatTests(unittest.TestCase):
    def test_code_wird_datei(self):
        from jarvis.core import app as A
        t, f = A.chat_out("Da:\n\n```python spiel.py\nprint(1)\n```\n\nViel Spass")
        self.assertEqual(f, [("spiel.py", b"print(1)\n")]); self.assertIn("📎 spiel.py", t); self.assertNotIn("```", t)

    def test_quellen_kurz(self):
        from jarvis.core import app as A
        t, _ = A.chat_out("Antwort.\n\nQuellen:\n- [Goal](https://www.goal.com/x)\n- [B](https://bundesliga.com/y)")
        self.assertEqual(t, "Antwort.\n\nQuellen: goal.com, bundesliga.com")


class ReminderTests(unittest.TestCase):
    def test_einzeln_loeschen(self):
        from jarvis.core import router as R, scheduler as S
        import datetime as dt
        class J:
            def __init__(s, a): s.args = a; s.func = S.fire; s.gone = False; s.next_run_time = dt.datetime.now(S.TZ) + dt.timedelta(hours=2)
            def remove(s): s.gone = True
        jobs = [J(("hsv gegen bayern", "erinnerung")), J(("müll", "erinnerung"))]
        class F:
            def get_jobs(s): return jobs
        old = S.sched; S.sched = F()
        try:
            self.assertIn("mehrere", R.route("lösche die erinnerung", "whatsapp")); self.assertFalse(any(j.gone for j in jobs))
            R.route("lösch die erinnerung an hsv", "whatsapp"); self.assertEqual([j.gone for j in jobs], [True, False])
        finally: S.sched = old


class PrivacyTests(unittest.TestCase):
    def test_codes_maskiert(self):
        t = brain_graph.mask_codes("Dein Code lautet 482917, oder ABC-123.")
        self.assertNotIn("482917", t); self.assertNotIn("ABC-123", t)


if __name__ == "__main__":
    unittest.main()
