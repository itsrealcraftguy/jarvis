import asyncio, tempfile, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class PcPower(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    def test_parse(self):
        from jarvis.integrations.pcpower import parse
        for t, want in [("fahr den pc runter", "shutdown"), ("schalte meinen pc aus", "shutdown"), ("starte den pc neu", "reboot"),
                        ("schalte den pc an", "wake"), ("weck meinen rechner", "wake"), ("pc einschalten", "wake"),
                        ("sperr den pc", "lock"), ("herunterfahren abbrechen", "cancel"), ("pc doch nicht ausschalten", "cancel"),
                        ("wie warm ist mein pc", None), ("sperr die nummer", None)]:
            self.assertEqual(parse(t), want, t)

    def test_magic_packet(self):
        from jarvis.integrations.pcpower import magic_packet
        p = magic_packet("aa:bb:cc:dd:ee:ff")
        self.assertEqual(len(p), 102); self.assertEqual(p[:6], b"\xff" * 6); self.assertEqual(p[6:12], bytes.fromhex("aabbccddeeff"))

    def test_shutdown_needs_yes(self):
        from jarvis.core import app as A, router as r, confirm
        calls = []
        async def pc(action, args, timeout=20):
            calls.append(args.get("cmd"))
            if args.get("cmd") == "busy": return {"ok": True, "result": {"busy": ["Codex arbeitet gerade"]}}
            if args.get("cmd") == "shutdown": return {"ok": True, "result": {"scheduled": "shutdown", "delay": 60}}
            return {"ok": True, "result": {}}
        with mock.patch.object(A, "pc_call", pc), mock.patch.dict(A.CLIENTS, {"pc": object()}):
            out = asyncio.run(A.pc_power("shutdown"))
            self.assertIn("Codex arbeitet gerade", out); self.assertNotIn("shutdown", calls)
            follow = r.route("ja", "whatsapp")
            self.assertEqual(follow, ("pcpower", "exec_shutdown"))
            out = asyncio.run(A.pc_power(follow[1]))
        self.assertIn("60 Sekunden herunter", out); self.assertIn("shutdown", calls)
        confirm._pending["fn"] = None

    def test_wake(self):
        from jarvis.core import app as A
        from jarvis.integrations import pcpower
        with mock.patch.dict(A.CLIENTS, {"pc": object()}):
            self.assertIn("läuft schon", asyncio.run(A.pc_power("wake")))
        with mock.patch.dict(A.CLIENTS, {}, clear=True):
            self.assertIn("Arch oder Windows", asyncio.run(A.pc_power("wake")))
            self.assertIn("noch nicht", asyncio.run(A.pc_power("wake_os", "arch")))
            state.put("pc_net", {"mac": "aa:bb:cc:dd:ee:ff"})
            sock = mock.MagicMock()
            async def run():
                with mock.patch.object(pcpower.socket, "socket", return_value=sock), mock.patch.object(A, "_watch_wake", mock.AsyncMock()):
                    return await A.pc_power("wake_os", "arch")
            out = asyncio.run(run())
        self.assertIn("Weckruf gesendet", out)
        self.assertTrue(sock.__enter__.return_value.sendto.called)
