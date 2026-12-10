import asyncio, tempfile, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class LocalVoice(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    def test_local_mode_uses_only_piper(self):
        from jarvis.voice import tts, eleven, piper
        state.put("brain_mode", "local")
        async def fake_stream(text): yield b"\x01\x00" * 2400
        no_cloud = mock.Mock(side_effect=AssertionError("Cloud-Stimme im Lokal-Modus"))
        with mock.patch.object(piper, "stream", fake_stream), mock.patch.object(tts.edge_tts, "Communicate", no_cloud), \
             mock.patch.object(tts.httpx, "AsyncClient", no_cloud), mock.patch.object(tts, "_gemini", no_cloud):
            self.assertFalse(tts.gemini_available())
            self.assertGreater(len(asyncio.run(tts.synth("Hallo Chef."))), 4800)
            for fn in (tts.edge_stream, tts.synth_stream, tts.google_stream):
                chunks = asyncio.run(self._collect(fn("Test.")))
                self.assertTrue(chunks and all(c == b"\x01\x00" * 2400 for c in chunks))
        with mock.patch.dict("os.environ", {"ELEVENLABS_API_KEY": "x", "ELEVENLABS_VOICE": "v"}):
            self.assertFalse(eleven.active("Hallo"))

    async def _collect(self, agen):
        return [c async for c in agen]

    def test_resample_to_24k(self):
        import io, wave
        from jarvis.voice import piper
        b = io.BytesIO()
        with wave.open(b, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(b"\x00\x10" * 22050)
        self.assertEqual(len(piper._wav_to_pcm24(b.getvalue())), 24000 * 2)
