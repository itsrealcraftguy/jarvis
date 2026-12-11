import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from jarvis.core import app
from jarvis.integrations import phone_messages


EXAMPLE = "Rufe meinen Papa an und sage ihm, ich komme etwas später nach Hause."
MESSAGE = "ich komme etwas später nach Hause."


class PhoneMessageTests(unittest.IsolatedAsyncioTestCase):
    def test_only_direct_commands_parse(self):
        self.assertEqual(phone_messages.parse(EXAMPLE), ("papa", MESSAGE))
        self.assertEqual(phone_messages.parse("Ruf Mama an, und sag ihr: „Bin um 18 Uhr da.“"),
                         ("mama", "Bin um 18 Uhr da."))
        for text in (f"Was passiert wenn ich sage: {EXAMPLE}", f"„{EXAMPLE}“",
                     "Ruf meinen Papa nicht an und sag ihm hallo.", "Ruf 112 an und sag ihr hallo."):
            self.assertIsNone(phone_messages.parse(text), text)
        self.assertEqual(phone_messages.parse("Ruf Papa an und sag ihm nicht, dass ich später komme."),
                         ("papa", ""))

    def test_only_unambiguous_domestic_mobile_contacts_pass(self):
        for value in ("+49 151 23456789", "0049 (151) 23456789", "0151-23456789"):
            self.assertEqual(phone_messages.mobile_number(value), "015123456789")
        for value in ("112", "+43 664 1234567", "089 12345678", "0900 1234567",
                      "0164 1234567", "015123456789@localhost", "01512345678"):
            self.assertIsNone(phone_messages.mobile_number(value))
        with patch.dict(os.environ, {"JARVIS_MOBILE_FLAT_CONFIRMED": "1",
                                     "JARVIS_CALL_CONTACTS": "papa=015123456789,Papa=017612345678"}):
            self.assertEqual(phone_messages.target("papa", MESSAGE), (None, "contact"))

    async def test_unconfirmed_tariff_never_contacts_phone_service_or_model(self):
        with patch.dict(os.environ, {"JARVIS_MOBILE_FLAT_CONFIRMED": "0",
                                     "JARVIS_CALL_CONTACTS": "papa=015123456789"}), \
                patch.object(phone_messages.httpx, "post") as post, \
                patch.object(app.codex_bridge, "ask", AsyncMock()) as ask:
            response = await app.answer(EXAMPLE, "pc")
        self.assertIn("Handy-Flatrate", response)
        post.assert_not_called()
        ask.assert_not_awaited()

    async def test_tool_and_telephone_input_cannot_place_call(self):
        with patch.object(phone_messages, "call") as call:
            await app._answer(EXAMPLE, "pc")
            await app.answer(EXAMPLE, "phone")
        call.assert_not_called()

    async def test_active_command_passes_alias_and_message_once(self):
        response = Mock()
        response.json.return_value = {"ok": True}
        with patch.dict(os.environ, {"JARVIS_MOBILE_FLAT_CONFIRMED": "1",
                                     "JARVIS_CALL_CONTACTS": "papa=015123456789",
                                     "INTERNAL_TOKEN": "test-key"}), \
                patch.object(phone_messages.httpx, "post", return_value=response) as post:
            status = await app.answer(EXAMPLE, "app")
        self.assertIn("gestartet", status)
        post.assert_called_once()
        self.assertEqual(post.call_args.kwargs["json"], {"contact": "papa", "message": MESSAGE})


class SipMessageTests(unittest.TestCase):
    def setUp(self):
        try:
            from jarvis.phone import sip_agent
        except ModuleNotFoundError as error:
            if error.name == "pjsua2":
                self.skipTest("SIP binding is optional")
            raise
        self.sip = sip_agent

    def test_tariff_gate_is_independent_of_core(self):
        with patch.dict(os.environ, {"JARVIS_MOBILE_FLAT_CONFIRMED": "0"}), \
                patch.object(self.sip, "_message_audio") as render, patch.object(self.sip, "Call") as call:
            self.assertEqual(self.sip._start_phone_message("papa", MESSAGE), "tariff")
        render.assert_not_called()
        call.assert_not_called()

    def test_render_failure_does_not_dial_and_success_dials_once(self):
        account = Mock()
        account.getInfo.return_value.regIsActive = True
        with patch.dict(os.environ, {"JARVIS_MOBILE_FLAT_CONFIRMED": "1",
                                     "JARVIS_CALL_CONTACTS": "papa=015123456789"}), \
                patch.object(self.sip, "acc", account), patch.object(self.sip, "CALLS", []), \
                patch.object(self.sip, "Call") as dial, patch.object(self.sip.pj, "CallOpParam"), \
                patch.object(self.sip.threading, "Thread"), patch.object(self.sip, "_message_audio") as render:
            render.side_effect = TimeoutError
            self.assertEqual(self.sip._start_phone_message("papa", MESSAGE), "audio")
            dial.assert_not_called()
            render.side_effect = None
            render.return_value = b"pcm"
            self.assertEqual(self.sip._start_phone_message("papa", MESSAGE), "")
            dial.assert_called_once_with(account, message_pcm=b"pcm")
            called_uri = dial.return_value.makeCall.call_args.args[0]
            self.assertEqual(called_uri, f"sip:015123456789@{self.sip.REG}")
            self.assertEqual(self.sip._start_phone_message("papa", MESSAGE), "busy")
            dial.return_value.makeCall.assert_called_once()

    def test_message_on_mailbox_waits_for_beep(self):
        call = Mock(active=True, port=Mock(), ringing_done=Mock(), message_pcm=b"pcm")
        call.screen.return_value = ("mailbox", "Sprechen Sie nach dem Signalton")
        with patch.object(self.sip.time, "sleep"):
            self.sip.Call.play_phone_message(call)
        call.leave_voicemail.assert_called_once_with(b"pcm")
        call.port.speak.assert_not_called()

    def test_message_reaches_port_and_hangs_up_without_owner_routing(self):
        call = Mock(active=True, port=Mock(), ringing_done=Mock(), message_pcm=b"pcm")
        call.port.speaking.return_value = False
        call.screen.return_value = ("human", "Hallo?")
        with patch.object(self.sip, "CALLS", [call]), patch.object(self.sip.time, "sleep"):
            self.assertIsNone(self.sip._owner_call())
            self.sip.Call.play_phone_message(call)
        call.port.speak.assert_called_once_with(b"pcm")
        call.hang.assert_called_once()
