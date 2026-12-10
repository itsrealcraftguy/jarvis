import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from jarvis.core import access, app, focus, notify, router, state
from jarvis.integrations import project_inbox, school_changes


class Everyday(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for override in (
            patch.object(state, "F", Path(tmp.name) / "state.json"),
            patch.object(project_inbox, "DIR", Path(tmp.name) / "photos"),
            patch.object(project_inbox, "CANDIDATES", {}),
            patch.dict("os.environ", {"DASH_KEY": "test-key", "TELEGRAM_CHAT_ID": "42", "TELEGRAM_TOKEN": "testing"}),
        ):
            override.start()
            self.addCleanup(override.stop)

    async def test_exact_bad_transcript_uses_spotify_without_model(self):
        spotify = AsyncMock(return_value={"ok": True, "result": {"running": True, "title": "Test"}})
        with patch.object(app, "CLIENTS", {"pc": object()}), patch.object(app, "pc_call", spotify), \
                patch.object(app.codex_bridge, "ask", AsyncMock(side_effect=AssertionError("Model called"))):
            self.assertIn("Test", await app._answer("Spill a meine Musik.", "pc"))
        spotify.assert_awaited_once_with("spotify", {"cmd": "play"})
        self.assertNotEqual(router.route("Spill a meine Musik nicht.", "pc"), ("music", "play", {}, ""))
        self.assertIn("Meinen Sie", router.route("Spill a meine Musi.", "pc"))

    def test_focus_queues_only_normal_messages_and_keeps_real_delivery(self):
        focus.command("start", 25)
        with patch.object(notify, "_bot_on", return_value=False), patch.object(notify.httpx, "post",
                return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})) as send:
            self.assertTrue(notify.text("Normale Nachricht"))
            send.assert_not_called()
            self.assertTrue(notify.text("Dringend", urgent=True))
            send.assert_called_once()
        self.assertIn("Normale Nachricht", focus.command("stop", 0))
        self.assertFalse(focus.active())
        self.assertEqual(access.decide("Fokus an", "gast"), "deny")

    async def test_inbox_stores_notes_and_authenticated_images(self):
        result = await app._answer("Leg für Beispielprojekt ab: Idee fürs Startmenü", "whatsapp")
        self.assertIn("abgelegt", result)
        jpg = base64.b64encode(b"\xff\xd8\xfftest").decode()
        client = TestClient(app.app)
        self.addCleanup(client.close)
        headers = {"x-dash-key": "test-key"}
        self.assertEqual(client.get("/api/app/projects").status_code, 401)
        reply = client.post("/api/app/talk", headers=headers, json={
            "text": "Leg für Beispielprojekt ab", "speak": False,
            "attachment": {"mime": "image/jpeg", "encoded": jpg}})
        self.assertIn("abgelegt", reply.json()["reply"])
        entries = client.get("/api/app/projects", headers=headers).json()["entries"]
        self.assertEqual(entries[1]["text"], "Idee fürs Startmenü")
        image_url = "/api/app/projects/image/" + entries[0]["image"]
        self.assertEqual(client.get(image_url).status_code, 401)
        self.assertEqual(client.get(image_url, headers=headers).content, base64.b64decode(jpg))

    def test_school_changes_uses_timetable_log_if_edupage_is_offline(self):
        school_changes.record([{"key": "chg:1", "text": "Mittwoch: Englisch fällt aus"}])
        with patch.object(school_changes.edupage, "notifications", side_effect=OSError):
            self.assertIn("Englisch fällt aus", school_changes.report())
        self.assertEqual(access.decide("Was hat sich seit gestern geändert?", "gast"), "deny")
