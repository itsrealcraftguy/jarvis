import asyncio, base64, tempfile, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class ClipAndFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    def test_routes(self):
        from jarvis.core import router as r
        self.assertEqual(r.route("Kopier: https://example.org/abc", "whatsapp"), ("clip", "set", "https://example.org/abc"))
        self.assertEqual(r.route("schick mir die zwischenablage", "whatsapp"), ("clip", "get"))
        self.assertEqual(r.route("schick mir die neueste datei aus downloads", "whatsapp"), ("pcfile", "latest"))

    def run_cmd(self, text, pc, device="whatsapp", **patches):
        from jarvis.core import app as A
        with mock.patch.object(A, "pc_call", pc), mock.patch.dict(A.CLIENTS, {"pc": object()}):
            return asyncio.run(A._answer(text, device))

    def test_clipboard(self):
        out = self.run_cmd("kopier: Hallo PC", mock.AsyncMock(return_value={"ok": True, "result": {"ok": True}}))
        self.assertIn("Zwischenablage am PC", out)
        out = self.run_cmd("schick mir die zwischenablage", mock.AsyncMock(return_value={"ok": True, "result": {"text": "abc", "kind": "text"}}))
        self.assertIn("📋 Zwischenablage vom PC:\nabc", out)
        out = self.run_cmd("schick mir die zwischenablage", mock.AsyncMock(return_value={"ok": True, "result": {"text": "", "kind": "image"}}))
        self.assertIn("ein Bild", out)

    def test_file(self):
        from jarvis.integrations import whatsapp
        pc = mock.AsyncMock(return_value={"ok": True, "result": {"name": "a.pdf", "size": 2048, "b64": base64.b64encode(b"%PDF").decode()}})
        with mock.patch.object(whatsapp, "bot_document", return_value=True) as doc:
            out = self.run_cmd("schick mir die neueste datei", pc)
        self.assertIn("„a.pdf“", out); self.assertEqual(doc.call_args.args[0], b"%PDF")
        out = self.run_cmd("schick mir die neueste datei", mock.AsyncMock(return_value={"ok": True, "result": {"error": "zu groß", "name": "film.mp4", "size": 900 * 1048576}}))
        self.assertIn("zu groß", out)
