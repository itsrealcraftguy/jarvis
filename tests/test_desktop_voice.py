import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import httpx

from jarvis.core import app, state
from jarvis.voice import eleven


class DesktopVoice(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        for setting in (patch.object(state, "F", Path(directory.name) / "state.json"),
                        patch.object(app, "_voice_notice_task", None),
                        patch.object(app, "_voice_notice_attempt", 0.0),
                        patch.object(app.notify, "text", return_value=True)):
            setting.start()
            self.addCleanup(setting.stop)

    async def test_unavailable_primary_uses_one_fallback_stream(self):
        async def offline(_):
            raise httpx.ConnectTimeout("test")
            yield b""

        async def fallback(_):
            yield b"fallback"

        ws = Mock(send_json=AsyncMock(), send_bytes=AsyncMock())
        with (patch.object(eleven, "desktop_available", return_value=True),
              patch.object(eleven, "stream", offline),
              patch.object(eleven, "pause_after_connection_failure") as pause,
              patch.object(app.tts, "edge_stream", fallback)):
            await app._desktop_speak(ws, "Test")
        pause.assert_called_once()
        ws.send_bytes.assert_awaited_once_with(b"fallback")
        self.assertEqual([call.args[0]["type"] for call in ws.send_json.await_args_list],
                         ["audio_start", "audio_end"])

    async def test_partial_primary_is_not_repeated_in_another_voice(self):
        async def partial(_):
            yield b"primary"
            raise httpx.ReadTimeout("test")

        ws = Mock(send_json=AsyncMock(), send_bytes=AsyncMock())
        with (patch.object(eleven, "desktop_available", return_value=True),
              patch.object(eleven, "stream", partial),
              patch.object(app.tts, "edge_stream") as fallback):
            await app._desktop_speak(ws, "Test")
        fallback.assert_not_called()
        ws.send_bytes.assert_awaited_once_with(b"primary")
        self.assertEqual([call.args[0]["type"] for call in ws.send_json.await_args_list],
                         ["audio_start", "audio_end"])

    async def test_notice_precedes_fallback_and_rearms_after_konrad(self):
        events = []

        def notice(text, **kwargs):
            self.assertTrue(kwargs["urgent"])
            self.assertIn("Brian", text)
            events.append("notice")
            return True

        async def fallback(_):
            events.append("fallback")
            yield b"\x00\x01"

        async def primary(_):
            events.append("primary")
            yield b"\x01\x02"

        ws = Mock(send_json=AsyncMock(), send_bytes=AsyncMock())
        with (patch.object(eleven, "desktop_available", return_value=False) as available,
              patch.object(eleven, "stream", primary),
              patch.object(app.tts, "edge_stream", fallback),
              patch.object(app.notify, "text", side_effect=notice),
              patch("jarvis.core.actions.log")):
            await app._desktop_speak(ws, "PC")
            reply = await app._app_reply("Handy", "Test", {"speak": True})
            self.assertEqual(reply["mime"], "audio/wav")
            available.return_value = True
            await app._desktop_speak(ws, "Konrad")
            available.return_value = False
            await app._desktop_speak(ws, "PC wieder im Ersatz")
        self.assertEqual(events, ["notice", "fallback", "fallback", "primary", "notice", "fallback"])
