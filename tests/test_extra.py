"""Tests: Spotify-Befehle, Codes aus Mails, Notbetrieb, Schul-Helfer, WhatsApp-Posteingang (ohne Netz).
Aufruf:  cd /opt/jarvis && PYTHONPATH=. .venv/bin/python -m unittest tests.test_extra -v
"""
import asyncio, datetime as dt, tempfile, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import router as R, state


class MusicRouting(unittest.TestCase):
    def test_befehle(self):
        self.assertEqual(R.route("spiel blinding lights auf spotify", "whatsapp")[:3], ("music", "play", {"query": "blinding lights"}))
        self.assertEqual(R.route("musik pause", "telegram")[:2], ("music", "pause"))
        self.assertEqual(R.route("nächster song", "phone")[:2], ("music", "next"))
        self.assertEqual(R.route("was läuft gerade", "whatsapp")[:2], ("music", "status"))
        self.assertEqual(R.route("spotify lautstärke 30", "whatsapp")[:3], ("music", "volume", {"value": .3}))
        self.assertIsNone(R.route("spiel mit mir", "whatsapp"))

    def test_echo_bleibt_echo(self):
        self.assertEqual(R.route("spiel blinding lights", "echo")[0], "echo")


class CodeTests(unittest.TestCase):
    def test_code_chat_und_telefon(self):
        from jarvis.integrations import google
        with mock.patch.object(google, "latest_code", return_value=("Bitwarden", "482917", 1)) as lc:
            out = R.route("sag mir den code von bitwarden", "whatsapp")
            self.assertIn("482917", out); self.assertIn("Bitwarden", out)
            self.assertEqual(lc.call_args[0][0], "bitwarden")
            self.assertIn("4 8 2, 9 1 7", R.route("was ist der code", "phone"))

    def test_kein_code(self):
        from jarvis.integrations import google
        with mock.patch.object(google, "latest_code", return_value=None):
            self.assertIn("keine Mail mit Code", R.route("kannst du mir den code sagen", "telegram"))

    def test_kein_fehlalarm(self):
        self.assertNotEqual((R.route("schreib mir einen code für flappy bird", "whatsapp") or ("",))[0], "Code")
        self.assertIn("Bestätigungsmodus", R.route("bestätigungsmodus aus", "whatsapp") or "Bestätigungsmodus")


class Fallback(unittest.TestCase):
    def test_notbetrieb_springt_ein(self):
        from jarvis.core import app as A
        from jarvis.brain import codex_bridge as B, local_llm as L, gemini_chat as G
        async def boom(*a, **k): raise RuntimeError("chatgpt_limit")
        async def local(prompt, max_tokens=320): return "Lokal geantwortet."
        tmp = tempfile.TemporaryDirectory(); old = state.F; state.F = Path(tmp.name) / "s.json"
        try:
            with mock.patch.object(B, "ask", boom), mock.patch.object(B, "ask_stream", boom), mock.patch.object(L, "available", return_value=True), mock.patch.object(L, "ask", local), mock.patch.object(G, "available", return_value=False):
                out = asyncio.run(A._answer("erklär mir kurz photosynthese bitte ausführlich", "telegram"))
                self.assertTrue(out.startswith("Lokal geantwortet.")); self.assertIn("Notbetrieb", out)
                out2 = asyncio.run(A._answer("und warum ist der himmel blau, erklär mal", "telegram"))
                self.assertEqual(out2, "Lokal geantwortet.")              # Hinweis nur einmal pro Tag
        finally: state.F = old; tmp.cleanup()

    def test_unreachable_chatgpt_uses_local_without_gemini(self):
        from jarvis.core import app as A
        from jarvis.brain import codex_bridge as B, local_llm as L, gemini_chat as G
        async def boom(*a, **k): raise RuntimeError("chatgpt_unavailable")
        seen = {}
        async def gem(*a, **k): raise AssertionError("Gemini darf nicht laufen")
        async def local(prompt, max_tokens=320): seen["p"] = prompt; return "Lokal geantwortet."
        tmp = tempfile.TemporaryDirectory(); old = state.F; state.F = Path(tmp.name) / "s.json"
        try:
            with mock.patch.object(B, "ask", boom), mock.patch.object(B, "ask_stream", boom), mock.patch.object(G, "available", return_value=True), mock.patch.object(G, "ask", gem), mock.patch.object(L, "available", return_value=True), mock.patch.object(L, "ask", local):
                out = asyncio.run(A._answer("erklär mir kurz photosynthese bitte ausführlich", "whatsapp"))
                self.assertTrue(out.startswith("Lokal geantwortet.")); self.assertIn("Notbetrieb", out)
                self.assertNotIn("Geplante", seen["p"])                    # schlanker Prompt ohne geplante Nachrichten
        finally: state.F = old; tmp.cleanup()


class School(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
    def tearDown(self): state.F = self.old; self.tmp.cleanup()

    def test_hausaufgaben_nur_vor_schultag(self):
        from jarvis.integrations import schoolhelp as S
        today = dt.date.today(); tom = today + dt.timedelta(days=1)
        with mock.patch.object(S, "homework_items", return_value=[(tom, "Mathe S. 54 Nr. 3"), (tom + dt.timedelta(days=3), "Englisch Vokabeln")]):
            txt = S.homework_reminder_text()
            if tom.weekday() < 5: self.assertIn("Mathe S. 54", txt); self.assertNotIn("Englisch", txt)
            else: self.assertIsNone(txt)

    def test_probe_nur_einmal(self):
        from jarvis.integrations import schoolhelp as S
        d = dt.date.today() + dt.timedelta(days=2)
        with mock.patch.object(S, "exam_items", return_value=[(d, "Mathe Schulaufgabe")]):
            self.assertIn("Mathe Schulaufgabe", S.exam_nudge_text())
            self.assertIsNone(S.exam_nudge_text())


class Inbox(unittest.TestCase):
    def test_eigene_jarvis_nachrichten_raus(self):
        from jarvis.integrations import whatsapp as W
        L = [{"chat": "4915550001@s.whatsapp.net", "from": "4915550001@s.whatsapp.net", "name": "Jarvis", "text": "hi", "kind": None},
             {"chat": "4915550002@s.whatsapp.net", "from": "4915550002@s.whatsapp.net", "name": "Max", "text": "zocken?", "kind": None}]
        r = mock.Mock(); r.json.return_value = L
        with mock.patch.object(W.httpx, "get", return_value=r), mock.patch.object(W, "bot_status", return_value={"me": "4915550001:1@s.whatsapp.net"}):
            self.assertEqual([x["name"] for x in W.inbox()], ["Max"])

    def test_leer(self):
        from jarvis.integrations import whatsapp as W
        with mock.patch.object(W, "inbox", return_value=[]): self.assertIn("Keine neuen", W.inbox_summary())


if __name__ == "__main__":
    unittest.main()
