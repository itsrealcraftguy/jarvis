import asyncio, tempfile, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class FakeProc:
    def __init__(self, lines): self._l = list(lines); self.returncode = None; self.stderr = self
    async def readline(self): return self._l.pop(0) if self._l else b""
    def terminate(self): self.returncode = 0
    def kill(self): self.returncode = -9
    async def wait(self): return 0


class Tunnel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
        from jarvis.core import webtunnel as T; self.T = T; T._proc = None

    def tearDown(self):
        self.T._proc = None; state.F = self.old; self.tmp.cleanup()

    def test_public_surface_is_minimal(self):
        from fastapi.testclient import TestClient
        from jarvis.core import websession
        c = TestClient(self.T.public)
        for path in ("/hud", "/control", "/memory", "/api/memory", "/api/mission", "/api/devices", "/brain", "/health", "/api/ask"):
            self.assertEqual(c.get(path).status_code, 404, path)
        self.assertEqual(c.get("/w").status_code, 200)
        self.assertEqual(c.get("/api/palette").status_code, 401)
        self.assertEqual(c.post("/api/app/talk", json={"text": "hi"}).status_code, 401)
        self.assertEqual(c.get("/w", headers={"X-Dash-Key": "x"}).status_code, 403)
        tok = websession.login(websession.request_code())
        self.assertEqual(c.get("/api/palette", headers={"X-Web-Session": tok}).status_code, 200)
        self.assertEqual(c.post("/api/app/talk", content=b"x" * (3 * 1024 * 1024 + 10), headers={"X-Web-Session": tok, "Content-Type": "application/json"}).status_code, 413)

    def test_start_and_idle_stop(self):
        T = self.T
        from jarvis.core import websession
        lines = [b"INF Requesting new quick Tunnel\n", b"INF |  https://brave-fox-123.trycloudflare.com  |\n"]
        async def run():
            with mock.patch.object(T, "BIN", Path("/bin/true")), mock.patch.object(T.asyncio, "create_subprocess_exec", mock.AsyncMock(return_value=FakeProc(lines))):
                url = await T.start()
            self.assertEqual(url, "https://brave-fox-123.trycloudflare.com"); self.assertEqual(T.running(), url)
            websession.request_code(); await T.idle_check(); self.assertTrue(T.running())      # Code gueltig -> bleibt offen
            state.put("web_code", {}); await T.idle_check(); self.assertEqual(T.running(), "")  # nichts mehr gueltig -> zu
        asyncio.run(run())

    def test_no_url_means_no_tunnel(self):
        T = self.T
        async def run():
            with mock.patch.object(T, "BIN", Path("/bin/true")), mock.patch.object(T.asyncio, "create_subprocess_exec", mock.AsyncMock(return_value=FakeProc([b"ERR failed\n"]))):
                return await T.start(timeout=1)
        self.assertEqual(asyncio.run(run()), ""); self.assertEqual(T.running(), "")
