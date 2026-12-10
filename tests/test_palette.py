import tempfile, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class Palette(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    def test_every_direct_command_has_a_real_route(self):
        """Die Palette bietet nichts an, was Jarvis nicht fest versteht (sonst wuerde nur ChatGPT raten)."""
        from jarvis.core import palette, router as r
        missing = []
        with mock.patch("jarvis.integrations.lights.set_rooms", create=True):
            for it in palette.items():
                if "say" in it and not it["ask"] and r.route(it["say"], "whatsapp") is None: missing.append(it["say"])
        self.assertEqual(missing, [])

    def test_api_requires_key(self):
        from fastapi.testclient import TestClient
        from jarvis.core import app as A
        with mock.patch.dict("os.environ", {"DASH_KEY": "k" * 20}):
            c = TestClient(A.app)
            self.assertEqual(c.get("/api/palette").status_code, 401)
            d = c.get("/api/palette", headers={"X-Dash-Key": "k" * 20}).json()
        self.assertTrue(any(i.get("open") == "/memory" for i in d["items"]))
        self.assertTrue(any(i.get("say") == "boote macos" for i in d["items"]))
