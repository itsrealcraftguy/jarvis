import json, time, unittest
from unittest import mock
from jarvis.core import state


class Timeline(unittest.TestCase):
    def test_merges_real_sources_sorted(self):
        from jarvis.core import timeline as T
        from jarvis.core.config import DATA
        now = time.time()
        (DATA / "actions.jsonl").write_text(json.dumps({"ts": now - 60, "k": "Licht", "d": "Zimmer an"}) + "\n" + json.dumps({"ts": now - 99 * 86400, "k": "Alt", "d": "x"}) + "\n")
        ch = DATA / "chat-history"; ch.mkdir(exist_ok=True)
        import datetime as dt
        d = dt.datetime.now(T.TZ)
        (ch / f"{d:%Y-%m-%d}.jsonl").write_text(json.dumps({"at": d.isoformat(), "dev": "whatsapp", "user": "Hallo", "jarvis": "Chef."}) + "\n")
        with mock.patch.object(T, "_memory", return_value=[]):
            ev = T.events(7)
        self.assertEqual([e["kind"] for e in ev[:2]], ["gespräch", "aktion"])
        self.assertEqual(ev[0]["detail"], "Chef."); self.assertNotIn("Alt: x", [e["title"] for e in ev])

    def test_api_requires_key(self):
        from fastapi.testclient import TestClient
        from jarvis.core import app as A
        with mock.patch.dict("os.environ", {"DASH_KEY": "k" * 20}):
            self.assertEqual(TestClient(A.app).get("/api/timeline").status_code, 401)
