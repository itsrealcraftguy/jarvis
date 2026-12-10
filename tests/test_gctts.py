import asyncio, base64, tempfile, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class Resp:
    def __init__(self, code=200, pcm=b"\x01\x00" * 1200):
        self.status_code = code; self._pcm = pcm; self.text = '{"audioContent": "x"}' if code == 200 else "denied"
    def json(self): return {"audioContent": base64.b64encode(self._pcm).decode()}


class Client:
    calls = []
    def __init__(self, *a, **k): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def post(self, url, params=None, json=None):
        Client.calls.append(json["input"]["text"]); return Resp()


class GoogleVoice(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
        from jarvis.voice import gctts as G; self.G = G
        self.p = [mock.patch.object(G, "KEY_FILE", Path(self.tmp.name) / "k"), mock.patch.object(G, "CACHE", Path(self.tmp.name) / "c"),
                  mock.patch.object(G.httpx, "AsyncClient", Client)]
        for x in self.p: x.start()
        G._down_until = 0; Client.calls = []

    def tearDown(self):
        for x in self.p: x.stop()
        state.F = self.old; self.tmp.cleanup()

    def test_key_route_and_save(self):
        from jarvis.core import router as r
        k = "AIza" + "x" * 35
        self.assertEqual(r.route(f"Google-Stimme-Schlüssel: {k}", "whatsapp"), ("gctts_key", k))
        self.assertFalse(self.G.active())
        self.assertTrue(asyncio.run(self.G.save_key(k))); self.assertTrue(self.G.active("Hallo"))

    def test_stream_cache_and_cap(self):
        self.G.KEY_FILE.write_text("AIza" + "y" * 35)
        out = asyncio.run(self.G.synth("Guten Abend, Chef. Alles ruhig."))
        self.assertEqual(len(Client.calls), 2); self.assertGreater(len(out), 0)
        n = self.G.used()
        asyncio.run(self.G.synth("Guten Abend, Chef. Alles ruhig."))
        self.assertEqual(len(Client.calls), 2); self.assertEqual(self.G.used(), n)          # Cache: keine neuen Zeichen
        state.put("gctts_used", {self.G._month(): self.G.MONTH_CAP - 3})
        self.assertFalse(self.G.active("Das ist zu lang."))                                  # Kostenbremse
        state.put("gctts_used", {}); state.put("brain_mode", "local")
        self.assertFalse(self.G.active("Hallo"))                                             # Lokal-Modus

    def test_tts_prefers_google(self):
        from jarvis.voice import tts
        self.G.KEY_FILE.write_text("AIza" + "z" * 35)
        no_edge = mock.Mock(side_effect=AssertionError("Ersatzstimme trotz Google-Stimme"))
        with mock.patch.object(tts.edge_tts, "Communicate", no_edge), mock.patch.object(tts, "_charon_sparsam", mock.AsyncMock(return_value=None)):
            chunks = asyncio.run(self._collect(tts.synth_stream("Hallo Chef.")))
        self.assertTrue(chunks)

    async def _collect(self, agen): return [c async for c in agen]
