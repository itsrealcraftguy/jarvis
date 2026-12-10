import asyncio, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class Coding(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
        from jarvis.integrations import coding; self.C = coding

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    Q = {"kind": "question", "key": "s1:c1:0", "session": "01a24171-8660-7993-9cb8-89d4fe31b9d1", "cwd": "/home/x/Projekte/Raumschiff",
         "project": "Raumschiff", "text": "Soll die Menüleiste im Vollbild ausgeblendet werden?", "options": ["Ja, ausblenden", "Nein, sichtbar lassen"]}

    def test_question_once_and_answer(self):
        from jarvis.core import router as r, app as A
        msg = self.C.handle_event(dict(self.Q))
        self.assertIn("Rückfrage zum Projekt Raumschiff", msg); self.assertIn("A) Ja, ausblenden", msg); self.assertIn("Codex 1", msg)
        self.assertIsNone(self.C.handle_event(dict(self.Q)))                      # nie doppelt
        self.assertEqual(r.route("Codex 1 B", "whatsapp"), ("codexanswer", 1, "B"))
        self.assertEqual(r.route("codex: ja, soll er machen und weiterbauen", "whatsapp"), ("codexanswer", None, "ja, soll er machen und weiterbauen"))
        pc = mock.AsyncMock(return_value={"ok": True, "result": {"started": True}})
        with mock.patch.object(A, "pc_call", pc), mock.patch.dict(A.CLIENTS, {"pc": object()}):
            out = asyncio.run(A.codex_answer(1, "B"))
        self.assertIn("Antwort übermittelt", out)
        self.assertEqual(pc.call_args.args[1]["text"], "Nein, sichtbar lassen")
        self.assertEqual(pc.call_args.args[1]["session"], self.Q["session"])
        self.assertEqual(self.C.open_questions(), [])
        self.assertIsNone(r.route("codex: noch was", "whatsapp"))                # keine offene Frage -> kein Abfangen

    def test_no_false_success(self):
        from jarvis.core import app as A
        self.C.handle_event(dict(self.Q))
        with mock.patch.object(A, "pc_call", mock.AsyncMock(return_value={"ok": True, "result": {"started": False, "error": "kein neuer Arbeitsschritt"}})), \
             mock.patch.dict(A.CLIENTS, {"pc": object()}):
            out = asyncio.run(A.codex_answer(None, "ja"))
        self.assertIn("nicht angekommen", out); self.assertEqual(len(self.C.open_questions()), 1)

    def test_limit_resume_only_after_confirmation(self):
        from jarvis.core import app as A
        past = time.time() - 120
        msg = self.C.handle_event({"kind": "limit", "key": f"limit:Wochenlimit:{past}", "session": self.Q["session"], "cwd": "/x", "project": "Raumschiff",
                                   "window": "Wochenlimit", "resets_at": past})
        self.assertIn("Wochenlimit", msg)
        still = {"ok": True, "result": {"ordinaryUsageAllowed": False, "rateLimits": {"secondary": {"usedPercent": 100, "resetsAt": time.time() + 3600}}}}
        sent = []
        with mock.patch.object(A, "pc_call", mock.AsyncMock(return_value=still)), mock.patch.dict(A.CLIENTS, {"pc": object()}), \
             mock.patch.object(A.notify, "text", lambda m: sent.append(m)):
            asyncio.run(A._coding_limit_job())
        self.assertEqual(sent, []); self.assertIsNone(self.C.limit_due())          # neue echte Zeit, keine Meldung
        self.C.limit_update(resets_at=past)
        calls = []
        async def pc(action, args, timeout=20):
            calls.append(action)
            if action == "codex_limits": return {"ok": True, "result": {"ordinaryUsageAllowed": True, "rateLimits": {"secondary": {"usedPercent": 12}}}}
            return {"ok": True, "result": {"started": True}}
        with mock.patch.object(A, "pc_call", pc), mock.patch.dict(A.CLIENTS, {"pc": object()}), mock.patch.object(A.notify, "text", lambda m: sent.append(m)):
            asyncio.run(A._coding_limit_job())
        self.assertEqual(calls, ["codex_limits", "codex_resume"])
        self.assertEqual(len(sent), 1); self.assertIn("arbeitet wieder: Raumschiff", sent[0])
        with mock.patch.object(A, "pc_call", pc), mock.patch.dict(A.CLIENTS, {"pc": object()}), mock.patch.object(A.notify, "text", lambda m: sent.append(m)):
            asyncio.run(A._coding_limit_job())
        self.assertEqual(len(sent), 1)                                             # keine Wiederholung
