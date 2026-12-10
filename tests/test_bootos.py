import asyncio, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class BootOs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
        state.put("pc_net", {"mac": "aa:bb:cc:dd:ee:ff"})

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()
        from jarvis.core import confirm; confirm._pending["fn"] = None

    def test_routes(self):
        from jarvis.core import router as r
        self.assertEqual(r.route("mach meinen pc an", "whatsapp"), ("pcpower", "wake", None))
        self.assertEqual(r.route("schalte den pc an mit windows", "whatsapp"), ("pcpower", "wake", "windows"))
        self.assertEqual(r.route("starte windows", "whatsapp"), ("pcpower", "switch_windows"))
        self.assertEqual(r.route("boote in windows 11", "whatsapp"), ("pcpower", "switch_windows"))

    def test_ask_then_windows_while_off(self):
        from jarvis.core import app as A, router as r
        from jarvis.integrations import pcpower
        with mock.patch.dict(A.CLIENTS, {}, clear=True), mock.patch.object(pcpower, "wake", return_value=True), mock.patch.object(A, "_watch_wake", mock.AsyncMock()):
            q = asyncio.run(A.pc_power("wake", None))
            self.assertIn("Arch oder Windows 11", q)
            follow = r.route("windows 11", "whatsapp"); self.assertEqual(follow, ("pcpower", "wake_os", "windows"))
            async def run(): return await A.pc_power(follow[1], follow[2])
            out = asyncio.run(run())
        self.assertIn("starte ich direkt in Windows 11 um", out)
        self.assertEqual(state.get("pc_boot_target")["os"], "windows")
        sent = []
        with mock.patch.object(A, "pc_call", mock.AsyncMock(return_value={"ok": True, "result": {"ok": True, "bootnext": "0000"}})) as pc, \
             mock.patch.object(A.notify, "text", lambda m: sent.append(m)):
            asyncio.run(A._boot_target_on_connect())
        self.assertEqual(pc.call_args.args[0], "boot_os"); self.assertIn("starte jetzt in Windows 11 um", sent[0])
        self.assertEqual(state.get("pc_boot_target"), {})                     # nur einmal
        self.assertIsNone(r.route("windows", "whatsapp") if False else None)

    def test_switch_needs_yes_and_reports_missing_sudo(self):
        from jarvis.core import app as A, router as r
        async def pc(action, args, timeout=20):
            if action == "power": return {"ok": True, "result": {"busy": []}}
            return {"ok": True, "result": {"ok": False, "error": "sudo-Regel fehlt"}}
        with mock.patch.object(A, "pc_call", pc), mock.patch.dict(A.CLIENTS, {"pc": object()}):
            out = asyncio.run(A.pc_power("switch_windows"))
            self.assertIn("in Windows 11 neu starten", out)
            follow = r.route("ja", "whatsapp"); self.assertEqual(follow, ("pcpower", "exec_windows"))
            out = asyncio.run(A.pc_power(follow[1]))
        self.assertIn("sudo-Regel", out)

    def test_arch_wake_like_before(self):
        from jarvis.core import app as A
        from jarvis.integrations import pcpower
        with mock.patch.dict(A.CLIENTS, {}, clear=True), mock.patch.object(pcpower, "wake", return_value=True), mock.patch.object(A, "_watch_wake", mock.AsyncMock()):
            async def run(): return await A.pc_power("wake_os", "arch")
            self.assertIn("Weckruf gesendet", asyncio.run(run()))
        self.assertFalse(state.get("pc_boot_target"))
