import asyncio, tempfile, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class Downloads(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()
        from jarvis.core import confirm; confirm._pending["fn"] = None

    def test_routes(self):
        from jarvis.core import router as r
        for t in ("räum meine downloads auf", "downloads aufräumen", "sortier den downloads-ordner"):
            self.assertEqual(r.route(t, "whatsapp"), ("downloads", "plan"), t)
        self.assertEqual(r.route("downloads rückgängig", "whatsapp"), ("downloads", "undo"))

    def test_preview_then_yes_then_apply(self):
        from jarvis.core import app as A, router as r
        calls = []
        async def pc(action, args, timeout=20):
            calls.append(args["cmd"])
            if args["cmd"] == "plan": return {"ok": True, "result": {"counts": {"Videos": 10, "Bilder": 5}, "total": 15, "stay": 2}}
            return {"ok": True, "result": {"moved": 15}}
        with mock.patch.object(A, "pc_call", pc), mock.patch.dict(A.CLIENTS, {"pc": object()}):
            out = asyncio.run(A._answer("räum meine downloads auf", "whatsapp"))
            self.assertIn("15 Dateien", out); self.assertIn("10 × Videos", out); self.assertEqual(calls, ["plan"])
            out = asyncio.run(A._answer("ja", "whatsapp"))
        self.assertIn("15 Dateien einsortiert", out); self.assertEqual(calls, ["plan", "apply"])
