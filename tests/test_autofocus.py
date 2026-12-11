import asyncio, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class AutoFocus(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    def test_gaming_turns_focus_on_and_collects(self):
        from jarvis.core import app as A, focus, notify
        pc = mock.AsyncMock(return_value={"ok": True, "result": {"gaming": "Rocket League", "coding": False}})
        with mock.patch.object(A, "pc_call", pc), mock.patch.dict(A.CLIENTS, {"pc": object()}):
            asyncio.run(A._activity_job())
        self.assertTrue(focus.active()); self.assertEqual(state.get("pc_activity")["gaming"], "Rocket League")
        sent = []
        with mock.patch.object(notify, "_bot_on", return_value=True), \
             mock.patch("jarvis.integrations.whatsapp.bot_text", lambda m: sent.append(m) or True), \
             mock.patch("jarvis.core.transcript.append", lambda *a, **k: None):
            self.assertTrue(notify.text("Neue Mail von Max"))            # normal -> gesammelt
            self.assertEqual(sent, [])
            notify.text("Codex-Rückfrage", urgent=True)                    # dringend -> sofort
            self.assertEqual(sent, ["Codex-Rückfrage"])
            v = state.get("focus_mode"); v["until"] = time.time() - 1; state.put("focus_mode", v)   # Spiel vorbei
            focus.deliver()
        self.assertIn("Rocket League ist vorbei", sent[-1]); self.assertIn("Neue Mail von Max", sent[-1])

    def test_manual_focus_not_shortened(self):
        from jarvis.core import focus
        focus.command("start", 120)
        until = state.get("focus_mode")["until"]
        focus.auto("Ihre Runde Minecraft")
        self.assertEqual(state.get("focus_mode")["until"], until); self.assertIsNone(state.get("focus_mode").get("auto"))

    def test_codex_question_is_urgent(self):
        from fastapi.testclient import TestClient
        from jarvis.core import app as A
        calls = []
        with mock.patch.dict("os.environ", {"INTERNAL_TOKEN": "t" * 20}), mock.patch.object(A.notify, "text", lambda m, urgent=False: calls.append(urgent)):
            TestClient(A.app).post("/api/coding/event", headers={"Authorization": "Bearer " + "t" * 20},
                                   json={"kind": "question", "key": "x1", "session": "s", "cwd": "/p", "project": "P", "text": "Ja oder nein?", "options": []})
        self.assertEqual(calls, [True])
