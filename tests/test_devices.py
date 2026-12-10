import tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class Devices(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    def test_collect_real_values_only(self):
        from jarvis.core import devices as D
        state.put("pc_last", {"ts": time.time(), "i": {"cpu_pct": 12, "cpu_temp": 50, "ram_used_gb": 8, "ram_total_gb": 32,
                                                       "gpu": {"util": 40, "temp": 60, "vram_used_mb": 6144, "vram_total_mb": 12288}}})
        with mock.patch.object(D, "_get", return_value=None), mock.patch.object(D, "_svc", return_value=False):
            out = {d["id"]: d for d in D.collect({"pc": object()})}
        self.assertEqual(out["pc"]["status"], "ok"); self.assertEqual(out["pc"]["metrics"]["vram_pct"], 50); self.assertEqual(out["pc"]["metrics"]["ram_pct"], 25)
        self.assertEqual(out["echo"]["status"], "off"); self.assertEqual(out["sip"]["status"], "off")
        self.assertEqual(out["watch"]["status"], "setup"); self.assertNotIn("battery", out["phone"]["metrics"])
        self.assertIn("disk_pct", out["server"]["metrics"])
        with mock.patch.object(D, "_get", return_value=None), mock.patch.object(D, "_svc", return_value=False):
            out = {d["id"]: d for d in D.collect({})}
        self.assertEqual(out["pc"]["status"], "off"); self.assertEqual(out["pc"]["metrics"], {})          # kein alter Wert als "live"

    def test_api_requires_key(self):
        from fastapi.testclient import TestClient
        from jarvis.core import app as A
        with mock.patch.dict("os.environ", {"DASH_KEY": "k" * 20}):
            self.assertEqual(TestClient(A.app).get("/api/devices").status_code, 401)
