import json
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from jarvis.core import app
from jarvis.integrations import business_calls
from jarvis.phone.business_dialog import Dialog, PHRASES


PLAN = {
    "name": "Betrieb Test", "country": "it", "phone": "+39 06 12345678",
    "url": "https://example.com/contatti", "kind": "restaurant",
    "purpose": "Vorrei sapere se avete un tavolo disponibile.",
    "details": "Per quattro persone, sabato 12 dicembre alle 19.",
    "summary": "Tisch für vier am Samstag, 12. Dezember, um 19 Uhr.",
}
COMMAND = "Ruf ein Restaurant in Rom an und reserviere für 4 am Samstag um 19 Uhr."


class PrepareBusinessCall(unittest.IsolatedAsyncioTestCase):
    async def test_preview_confirmation_and_tariff(self):
        for enabled in ("", "de, it"):
            with patch.dict(os.environ, {"JARVIS_BUSINESS_LANDLINE_COUNTRIES": enabled}), \
                    patch.object(business_calls, "_pending", None), \
                    patch.object(business_calls, "code", return_value="321321"), \
                    patch.object(business_calls.codex_bridge, "ask_guest", AsyncMock(return_value=json.dumps(PLAN))), \
                    patch.object(business_calls, "phone_post", AsyncMock(return_value={"ok": True, "error": ""})) as post:
                preview = await app.answer(COMMAND, "whatsapp")
                self.assertIn(PLAN["url"], preview)
                post.assert_not_awaited()
                if not enabled:
                    self.assertIn("Tarif", preview)
                else:
                    self.assertIn("Anruf freigeben 321321", preview)
                    await app._answer("Anruf freigeben 321321", "pc")
                    await app.answer("Anruf freigeben 321321", "phone")
                    post.assert_not_awaited()
                response = await app.answer("Anruf freigeben 321321", "whatsapp")
                await app.answer("Anruf freigeben 321321", "whatsapp")
                if enabled:
                    self.assertIn("gestartet", response)
                    post.assert_awaited_once_with("/business_call", business_calls.fields(PLAN))
                else:
                    post.assert_not_awaited()

    def test_only_ordinary_landlines_and_direct_intents(self):
        self.assertEqual(business_calls.landline("0049 89 123456", "de"), "+4989123456")
        self.assertEqual(business_calls.landline("+39 06 123456", "it"), "+3906123456")
        for number, country in [("0900 1234567", "de"), ("032 1234567", "de"), ("112", "de"),
                                ("0176 12345678", "de"), ("+39 899 123456", "it"), ("+39 349 123456", "it"),
                                ("+3906123456@host", "it"), ("+3906123456", "de")]:
            self.assertIsNone(business_calls.landline(number, country))
        self.assertIsNone(business_calls.command("Wie kann ich ein Restaurant anrufen?"))
        self.assertIsNone(business_calls.command("Ruf das Restaurant nicht an."))


class BusinessDialogue(unittest.TestCase):
    def test_wait_resume_and_confirm_table(self):
        dialog = Dialog(PLAN)
        spoken = []
        hear = Mock(side_effect=["Sì certo", "Sì certo", "Dentro o fuori?", "Nessun costo e nessun deposito.", "È confermato."])
        turn = Mock(side_effect=[
            ("ask", "Drinnen oder draußen?"),
            ("say", "Un tavolo fuori, per favore."),
            ("offer", "Tisch für vier, 12. Dezember um 19 Uhr, draußen. Keine Gebühren oder Anzahlung."),
        ])
        messages = []

        def notice(text, *, urgent):
            self.assertTrue(urgent)
            messages.append(text)
            if "Telefonantwort 123456" in text:
                self.assertFalse(dialog.answer("reservierung bestätigen", "123456", ""))
                self.assertFalse(dialog.answer("telefonantwort", "000000", "Draußen"))
                self.assertTrue(dialog.answer("telefonantwort", "123456", "Draußen"))
                self.assertFalse(dialog.answer("telefonantwort", "123456", "Drinnen"))
            if "Reservierung bestätigen 654321" in text:
                self.assertNotIn(PHRASES["it"]["accept"], spoken)
                self.assertTrue(dialog.answer("reservierung bestätigen", "654321", ""))
            return True

        with patch.object(dialog, "_turn", turn), \
                patch.object(business_calls, "code", side_effect=["123456", "654321"]), \
                patch("jarvis.phone.business_dialog.notify.text", side_effect=notice):
            dialog.run(spoken.append, hear, lambda: True)
        self.assertIn("Draußen", turn.call_args_list[1].args)
        self.assertIn("Un tavolo fuori, per favore.", spoken)
        self.assertEqual(spoken.count(PHRASES["it"]["hold"]), 2)
        self.assertIn("Zusage übermittelt.", messages[-1])

    def test_declined_processing_ends_before_request(self):
        dialog = Dialog(PLAN)
        speak, turn = Mock(), Mock()
        with patch.object(dialog, "_turn", turn), patch.object(dialog, "_report") as report:
            dialog.run(speak, Mock(return_value="No, grazie."), lambda: True)
        self.assertEqual(speak.call_count, 2)
        turn.assert_not_called()
        self.assertIn("zugestimmt", report.call_args.args[0])

    def test_hotel_needs_adult_confirmation(self):
        dialog = Dialog(dict(PLAN, kind="hotel"))
        dialog.pin, dialog.expected = "123456", "reservierung bestätigen"
        self.assertFalse(dialog.answer("reservierung bestätigen", "123456", ""))
        self.assertTrue(dialog.answer("reservierung bestätigen", "123456", "Erwachsener übernimmt"))

    def test_sensitive_data_and_unauthorized_acceptance_stay_out_of_dialogue(self):
        dialog = Dialog(PLAN)
        self.assertEqual(dialog._turn([], "Mi dia la carta di credito")[0], "done")
        with patch.object(business_calls.codex_bridge, "ask_guest", AsyncMock(
                return_value='{"action":"say","text":"Accetto la prenotazione."}')) as model:
            self.assertEqual(dialog._turn([], "Va bene?")[0], "done")
            self.assertFalse(model.call_args.kwargs["web_search"])
