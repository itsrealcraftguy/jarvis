import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient

from jarvis.core import app, transcript
from jarvis.integrations import callbacks
from jarvis.phone.business_dialog import Dialog


class HistoryExport(unittest.IsolatedAsyncioTestCase):
    async def test_old_log_and_new_messages_are_exported_in_order(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"DASH_KEY": "test-key"}):
            data = Path(tmp)
            (data / "convlog").mkdir()
            (data / "convlog" / "2024-01-02.jsonl").write_text(
                '{"t":"08:00:00","user":"Älteste Nachricht","jarvis":"Ja"}\n'
                '{"t":"12:00:00","user":"Doppelt","archived":true}\n')
            with patch.object(transcript, "DATA", data), \
                    patch.object(app, "_owner_answer", AsyncMock(return_value="Letzte Antwort")):
                await app.answer("Neue Nachricht", "pc")
                client = TestClient(app.app)
                try:
                    self.assertEqual(client.get("/api/app/history.txt").status_code, 401)
                    result = client.get("/api/app/history.txt", headers={"x-dash-key": "test-key"})
                    self.assertEqual(result.status_code, 200)
                    self.assertIn("Jarvis-Verlauf.txt", result.headers["content-disposition"])
                    self.assertLess(result.text.index("Älteste Nachricht"), result.text.index("Neue Nachricht"))
                    self.assertLess(result.text.index("Neue Nachricht"), result.text.index("Letzte Antwort"))
                    self.assertNotIn("Doppelt", result.text)
                finally:
                    client.close()


class Callbacks(unittest.TestCase):
    def test_schedule_with_contact_and_channel(self):
        action, args = callbacks.command("Plane Rückruf bei Papa morgen um 18 Uhr per WhatsApp.")
        with patch.object(callbacks.scheduler, "sched") as scheduler:
            answer = callbacks.handle(action, args)
            self.assertIn("18:00", answer)
            self.assertEqual(scheduler.add_job.call_args.kwargs["args"], ["Papa", True])
        self.assertIn("https://wa.me/4915123456789", callbacks.link("+49 151 23456789"))

    def test_summary_requires_all_participants_to_agree_and_honors_withdrawal(self):
        for reply, further, handed_off in [
                ("Nein", ["Termin am Freitag"], False),
                ("Ja", ["Termin am Freitag", "Keine Zusammenfassung"], False),
                ("Ja", ["Termin am Freitag"], True)]:
            with self.subTest(reply=reply, further=further):
                dialog = Dialog({"country": "de"})
                speak = Mock()
                hear = Mock(side_effect=["Ja", reply, *further])

                def converse(speak, listen, active, phrases):
                    for _ in further:
                        listen(10)

                with patch.object(dialog, "_converse", side_effect=converse), \
                        patch("jarvis.phone.business_dialog.threading.Thread") as thread:
                    dialog.run(speak, hear, lambda: True)
                    self.assertEqual(thread.called, handed_off)
                    if handed_off:
                        self.assertEqual(thread.call_args.kwargs["args"], (["Termin am Freitag"],))
