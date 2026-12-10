import tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class WebAccess(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
        from jarvis.core import websession as W; self.W = W

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    def test_code_once_and_burn(self):
        W = self.W
        code = W.request_code(); self.assertEqual(len(code), 6)
        tok = W.login(code); self.assertTrue(tok and W.valid(tok))
        self.assertIsNone(W.login(code))                                         # nur einmal
        code = W.request_code()
        for _ in range(5): self.assertIsNone(W.login("000000" if code != "000000" else "111111"))
        self.assertIsNone(W.login(code))                                         # nach 5 Fehlversuchen verbrannt
        W.logout(tok); self.assertFalse(W.valid(tok))

    def test_expiry_and_revoke(self):
        W = self.W
        tok = W.login(W.request_code())
        S = state.get("web_sessions"); k = next(iter(S)); S[k]["until"] = time.time() - 1; state.put("web_sessions", S)
        self.assertFalse(W.valid(tok))
        tok = W.login(W.request_code()); self.assertEqual(W.revoke_all(), 1); self.assertFalse(W.valid(tok))
        c = W.request_code(); st = state.get("web_code"); st["until"] = time.time() - 1; state.put("web_code", st)
        self.assertIsNone(W.login(c))                                            # abgelaufen

    def test_routes(self):
        from jarvis.core import router as r
        self.assertEqual(r.route("web zugang", "whatsapp"), ("webaccess", "code"))
        self.assertEqual(r.route("web-sitzungen beenden", "whatsapp"), ("webaccess", "revoke"))

    def test_rights_limited(self):
        from fastapi.testclient import TestClient
        from jarvis.core import app as A
        c = TestClient(A.app)
        with mock.patch.object(A.notify, "text", lambda m: None), mock.patch.object(A.asyncio, "sleep", mock.AsyncMock()):
            self.assertEqual(c.post("/api/web/login", json={"code": "123456"}).status_code, 401)
            tok = c.post("/api/web/login", json={"code": self.W.request_code()}).json()["token"]
        h = {"X-Web-Session": tok}
        with mock.patch.dict("os.environ", {"DASH_KEY": "k" * 20}):
            self.assertEqual(c.get("/api/palette", headers=h).status_code, 200)
            for p in ("/api/memory", "/api/mission", "/api/devices"):
                self.assertEqual(c.get(p, headers=h).status_code, 401, p)       # Web-Sitzung: kein Zugriff
