import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import httpx

from jarvis.core import app, notice_context, notify, state
from jarvis.integrations import whatsapp


WARNING = "🖥️ Auf der Systempartition sind nur noch 5 Gigabyte frei."


class NoticeContext(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for override in (
            patch.object(state, "F", Path(tmp.name) / "state.json"),
            patch.object(app, "DATA_DIR", Path(tmp.name)),
            patch.object(app, "HISTORY", {}),
            patch.dict(os.environ, {"TELEGRAM_CHAT_ID": "42", "TELEGRAM_TOKEN": "testing"}),
        ):
            override.start()
            self.addCleanup(override.stop)

    def test_only_sent_owner_notifications_are_saved(self):
        sent = httpx.Response(200, json={"message_id": "notice-1"})
        failed = httpx.Response(503)
        with patch.object(whatsapp, "owner", return_value="owner"), patch.object(notify, "_bot_on", return_value=True):
            with patch.object(whatsapp.httpx, "post", side_effect=[sent, failed, sent]):
                notify.text(WARNING)
                self.assertFalse(whatsapp.bot_text("Nicht zugestellt"))
                whatsapp.bot_text("Normale Chatantwort", "owner")
        context = notice_context.prompt_context("whatsapp", "notice-1")
        self.assertIn(WARNING, context)
        recent = notice_context.prompt_context("whatsapp")
        self.assertNotIn("Nicht zugestellt", recent)
        self.assertNotIn("Normale Chatantwort", recent)
        self.assertEqual(notice_context.prompt_context("telegram"), "")

    def test_telegram_fallback_and_code_masking(self):
        sent = httpx.Response(200, json={"ok": True, "result": {"message_id": 99}})
        with patch.object(notify, "_bot_on", return_value=True), patch.object(notify.httpx, "post", side_effect=[httpx.Response(503), sent]):
            notify.text("Code 581260 für das Gerät")
        self.assertEqual(notice_context.prompt_context("whatsapp"), "")
        context = notice_context.prompt_context("telegram", 99)
        self.assertIn("Code ••••", context)
        self.assertNotIn("581260", context)

    async def test_short_whatsapp_reaction_includes_own_notice(self):
        notice_context.record("whatsapp", WARNING, "disk-warning")
        respond = AsyncMock(return_value=("Das Laufwerk ist fast voll, Chef.", None))
        send = Mock()
        with patch.object(app.codex_bridge, "ask", respond), patch.object(whatsapp, "bot_text", send):
            await app.wa_in({"jid": "owner", "text": "oh no"})
        prompt = respond.await_args.args[0]
        self.assertIn(WARNING, prompt)
        self.assertIn("Chef: oh no", prompt)
        self.assertEqual(send.call_args.args, ("Das Laufwerk ist fast voll, Chef.", "owner"))

    def test_older_quoted_notice_wins_over_latest(self):
        with patch.object(notice_context.time, "time", return_value=100_000):
            notice_context.record("whatsapp", WARNING, "disk-warning")
        with patch.object(notice_context.time, "time", return_value=105_000):
            notice_context.record("whatsapp", "Der Timer ist abgelaufen.", "timer")
            self.assertNotIn(WARNING, notice_context.prompt_context("whatsapp"))
            self.assertEqual(notice_context.prompt_context("whatsapp", "other-message"), "")
            quoted = notice_context.prompt_context("whatsapp", "disk-warning")
            self.assertIn(WARNING, quoted)
            self.assertNotIn("Der Timer", quoted)
