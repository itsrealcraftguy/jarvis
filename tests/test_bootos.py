import asyncio, tempfile, unittest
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

    def test_names(self):
        from jarvis.integrations.pcpower import os_of
        for t, k in [("boote macos", "macos"), ("boote macos 27", "macos"), ("starte mac os x", "macos"), ("boote windows", "windows"),
                     ("windows 11", "windows"), ("boote windows xp", "xp"), ("xp bitte", "xp"), ("boote windows nt", "nt"),
                     ("arch", "arch"), ("linux", "arch")]:
            self.assertEqual(os_of(t), k, t)

    def test_routes(self):
        from jarvis.core import router as r
        self.assertEqual(r.route("ey jarvis mach mal bitte meinen pc an und boote macos", "whatsapp"), ("pcpower", "wake", "macos"))
        self.assertEqual(r.route("mach meinen pc an", "whatsapp"), ("pcpower", "wake", None))
        self.assertEqual(r.route("Kannst du bitte mal PC anmachen?", "phone"), ("pcpower", "wake", None))
        self.assertEqual(r.route("schmeiß den rechner an", "phone"), ("pcpower", "wake", None))
        self.assertEqual(r.route("boote macos 27", "whatsapp"), ("pcpower", "switch", "macos"))
        self.assertEqual(r.route("boote windows xp", "whatsapp"), ("pcpower", "switch", "xp"))
        self.assertEqual(r.route("starte windows", "whatsapp"), ("pcpower", "switch", "windows"))

    def test_ask_then_xp_while_off(self):
        from jarvis.core import app as A, router as r
        from jarvis.integrations import pcpower
        with mock.patch.dict(A.CLIENTS, {}, clear=True), mock.patch.object(pcpower, "wake", return_value=True), mock.patch.object(A, "_watch_wake", mock.AsyncMock()):
            self.assertIn("Windows XP oder macOS", asyncio.run(A.pc_power("wake", None)))
            self.assertEqual(r.route("Arsch.", "phone"), ("pcpower", "wake_os", "arch"))           # Telefon-Verhoerer
            state.put("pc_wake_ask", __import__("time").time())
            follow = r.route("windows xp", "whatsapp"); self.assertEqual(follow, ("pcpower", "wake_os", "xp"))
            async def run(): return await A.pc_power(follow[1], follow[2])
            self.assertIn("in Windows XP um", asyncio.run(run()))
        sent = []
        with mock.patch.object(A, "pc_call", mock.AsyncMock(return_value={"ok": True, "result": {"ok": True}})) as pc, \
             mock.patch.object(A.notify, "text", lambda m: sent.append(m)):
            asyncio.run(A._boot_target_on_connect())
        self.assertEqual(pc.call_args.args[1]["os"], "xp"); self.assertIn("Windows XP", sent[0])

    def test_nt_is_honest(self):
        from jarvis.core import app as A
        with mock.patch.dict(A.CLIENTS, {}, clear=True):
            async def run(): return await A.pc_power("wake", "nt")
            self.assertIn("nicht als eigenen Eintrag", asyncio.run(run()))

    def test_switch_needs_yes(self):
        from jarvis.core import app as A, router as r
        calls = []
        async def pc(action, args, timeout=20):
            calls.append((action, args))
            if action == "power": return {"ok": True, "result": {"busy": []}}
            return {"ok": True, "result": {"ok": True}}
        with mock.patch.object(A, "pc_call", pc), mock.patch.dict(A.CLIENTS, {"pc": object()}):
            async def ask(): return await A.pc_power("switch", "macos")
            self.assertIn("in macOS neu starten", asyncio.run(ask()))
            self.assertFalse(any(a == "boot_os" for a, _ in calls))
            follow = r.route("ja", "whatsapp"); self.assertEqual(follow, ("pcpower", "exec_boot", "macos"))
            async def go(): return await A.pc_power(follow[1], follow[2])
            self.assertIn("startet in wenigen Sekunden in macOS", asyncio.run(go()))
        self.assertEqual([a for a, x in calls if a == "boot_os"], ["boot_os"])
