import asyncio, tempfile, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class DualCore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
        from jarvis.brain import omniroute as O
        self.O = O; self.kp = mock.patch.object(O, "KEY_FILE", Path(self.tmp.name) / "k"); self.kp.start()
        O._down_until = 0

    def tearDown(self):
        self.kp.stop(); state.F = self.old; self.tmp.cleanup()

    def test_mode_switch(self):
        from jarvis.core import router as r, app as A
        self.assertEqual(r.route("jarvis wechsel auf lokal", "pc"), ("coreswitch", "local"))
        self.assertEqual(r.route("wechsel zurück auf cloud", "pc"), ("coreswitch", "cloud"))
        sent = []
        async def send(ev): sent.append(ev)
        gpu = {"ok": True, "result": {"gpu": {"name": "RTX 5070", "vram_used_mb": 2048, "vram_total_mb": 12227, "temp": 41}}}
        with mock.patch("jarvis.core.flows.send", send), mock.patch.object(A, "pc_call", mock.AsyncMock(return_value=gpu)), \
             mock.patch.dict(A.CLIENTS, {"pc": object()}), mock.patch.object(A.asyncio, "sleep", mock.AsyncMock()):
            out = asyncio.run(A.core_switch("local"))
        self.assertIn("Feierabend", out); self.assertEqual(self.O.brain_mode(), "local")
        self.assertIn("Lokaler Modus", r.route("welcher modus", "pc"))
        texts = [e.get("text", "") for e in sent if e.get("phase") == "step"]
        self.assertTrue(any("RTX 5070" in t and "VRAM 2.0/12 GB" in t for t in texts), texts)
        cs = [e for e in sent if e.get("type") == "core_switch"]; self.assertEqual(cs[0]["phase"], "start"); self.assertEqual(cs[-1]["phase"], "done")
        sent.clear()
        with mock.patch("jarvis.core.flows.send", send), mock.patch.dict(A.CLIENTS, {}, clear=True), mock.patch.object(A.asyncio, "sleep", mock.AsyncMock()):
            out = asyncio.run(A.core_switch("cloud"))
        self.assertEqual(self.O.brain_mode(), "cloud"); self.assertIn("Cloud", out)

    def test_local_never_calls_cloud(self):
        from jarvis.brain import codex_bridge as B
        state.put("brain_mode", "local")
        boom = mock.AsyncMock(side_effect=AssertionError("Cloud darf nicht laufen"))
        with mock.patch.object(B, "_answer", boom):
            with self.assertRaises(RuntimeError) as cm: asyncio.run(B.ask_stream("hi"))
            self.assertEqual(str(cm.exception), "local_mode")
            with self.assertRaises(RuntimeError): asyncio.run(B.ask_guest("hi", "sys"))
        boom.assert_not_called()
        self.assertFalse(self.O.usable())

    def test_omniroute_fallback_when_chatgpt_fails(self):
        from jarvis.brain import codex_bridge as B
        self.O.KEY_FILE.write_text("k" * 20)
        said = []
        async def on_sentence(x): said.append(x)
        with mock.patch.object(B, "_answer", mock.AsyncMock(side_effect=RuntimeError("chatgpt_limit"))), \
             mock.patch.object(self.O, "ask", mock.AsyncMock(return_value="Erster Satz. Zweiter Satz.")) as om:
            out = asyncio.run(B.ask_stream("hallo", on_sentence=on_sentence))
        self.assertEqual(out, "Erster Satz. Zweiter Satz."); self.assertEqual(said, ["Erster Satz.", "Zweiter Satz."])
        om.assert_awaited_once()

    def test_no_key_keeps_original_error(self):
        from jarvis.brain import codex_bridge as B
        with mock.patch.object(B, "_answer", mock.AsyncMock(side_effect=RuntimeError("chatgpt_limit"))):
            with self.assertRaises(RuntimeError) as cm: asyncio.run(B.ask_stream("hallo"))
        self.assertEqual(str(cm.exception), "chatgpt_limit")

    def test_key_only_saved_if_accepted(self):
        bad = mock.Mock(status_code=401); good = mock.Mock(status_code=200)
        with mock.patch.object(self.O.httpx, "get", return_value=bad): self.assertFalse(self.O.save_key("x" * 20))
        self.assertFalse(self.O.KEY_FILE.exists())
        with mock.patch.object(self.O.httpx, "get", return_value=good): self.assertTrue(self.O.save_key("y" * 20))
        self.assertEqual(self.O.KEY_FILE.read_text(), "y" * 20)
