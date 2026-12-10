import tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class RedAlert(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    def test_watchdog_sends_only_critical_and_changes(self):
        from jarvis.ops import watchdog as W
        now = time.time(); posts = []
        ok = mock.Mock(status_code=200)
        def post(url, json=None, headers=None, timeout=None): posts.append(json); return ok
        st = {"bad": {"Das Telefon": {"since": now, "n": 1, "err": "ist nicht angemeldet"},
                      "ChatGPT": {"since": now, "n": 5, "err": "Kontingent ist leer"},
                      "Mein WhatsApp": {"since": now, "n": 2, "err": "ist getrennt"}}}
        with mock.patch.object(W.httpx, "post", post):
            W._red_alert(st, now); W._red_alert(st, now)
            self.assertEqual(len(posts), 1)                                       # gleiche Lage -> nur einmal
            self.assertEqual([i["name"] for i in posts[0]["items"]], ["Mein WhatsApp"])   # ChatGPT nicht kritisch, Telefon erst 1x
            self.assertTrue(posts[0]["items"][0]["fix"])
            st["bad"] = {}; W._red_alert(st, now)
        self.assertEqual(posts[-1]["items"], [])                                  # Entwarnung

    def test_api_requires_token_and_broadcasts(self):
        from fastapi.testclient import TestClient
        from jarvis.core import app as A
        sent = []
        async def send(ev): sent.append(ev)
        c = TestClient(A.app)
        with mock.patch.dict("os.environ", {"INTERNAL_TOKEN": "t" * 20}), mock.patch("jarvis.core.flows.send", send):
            self.assertEqual(c.post("/api/redalert", json={"items": []}).status_code, 401)
            r = c.post("/api/redalert", json={"items": [{"name": "Das Internet", "err": "ist weg", "since": 1, "fix": "Router prüfen"}]}, headers={"Authorization": "Bearer " + "t" * 20})
            self.assertEqual(r.status_code, 200)
        self.assertEqual(sent[-1]["type"], "red_alert"); self.assertEqual(state.get("red_alert")[0]["name"], "Das Internet")
