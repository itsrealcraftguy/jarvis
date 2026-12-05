import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from jarvis.core import app


PATH = "/ws/voice?device=pc&protocol=1"
HEADERS = {"Authorization": "Bearer testing"}


class DesktopProtocol(unittest.TestCase):
    def setUp(self):
        for override in (
            patch.dict(os.environ, {"DEVICE_TOKEN_PC": "testing"}),
            patch.object(app, "CLIENTS", {}),
            patch.object(app, "TEXT_DESKTOPS", {}),
            patch.object(app, "PC_WAIT", {}),
            patch.object(app.state, "muted", return_value=False),
        ):
            override.start()
            self.addCleanup(override.stop)
        self.client = TestClient(app.app)
        self.addCleanup(self.client.close)

    def test_text_desktop_calls_only_advertised_actions(self):
        async def answer(text, device, **kwargs):
            self.assertEqual(device, "pc")
            action = "open_app" if text == "Öffne Firefox" else "screen"
            result = await app.pc_call(action, {"name": "firefox"})
            return result.get("result") if result["ok"] else result["error"]

        with patch.object(app, "answer", answer):
            with self.client.websocket_connect(PATH, headers=HEADERS) as ws:
                ws.send_json({"type": "desktop_hello", "actions": ["open_app"]})
                self.assertEqual(ws.receive_json(), {"type": "desktop_ready", "version": 1, "actions": ["open_app"]})
                self.assertEqual(ws.receive_json()["type"], "mute")

                ws.send_json({"type": "text", "text": "Öffne Firefox"})
                command = ws.receive_json()
                self.assertEqual((command["type"], command["action"], command["args"]),
                                 ("pc", "open_app", {"name": "firefox"}))
                ws.send_json({"type": "pc_result", "id": command["id"],
                              "result": {"ok": True, "result": "Firefox gestartet"}})
                self.assertEqual(ws.receive_json()["text"], "Firefox gestartet")

                ws.send_json({"type": "text", "text": "Zeig den Bildschirm"})
                reply = ws.receive_json()
                self.assertEqual(reply["type"], "reply")
                self.assertIn("nicht verfügbar", reply["text"])

    def test_legacy_desktop_cannot_be_displaced(self):
        with self.client.websocket_connect("/ws/voice?device=pc", headers=HEADERS) as original:
            self.assertEqual(original.receive_json()["type"], "mute")
            with self.client.websocket_connect(PATH, headers=HEADERS) as second:
                with self.assertRaises(WebSocketDisconnect) as error:
                    second.receive_json()
                self.assertEqual(error.exception.code, 4409)
            original.send_json({"type": "claim"})
            self.assertEqual(original.receive_json()["type"], "claim")

    def test_unsupported_registration_is_rejected(self):
        with self.client.websocket_connect(PATH, headers=HEADERS) as ws:
            ws.send_json({"type": "desktop_hello", "actions": ["shell_ro"]})
            with self.assertRaises(WebSocketDisconnect) as error:
                ws.receive_json()
            self.assertEqual(error.exception.code, 4400)
