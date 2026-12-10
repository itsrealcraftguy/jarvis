import json, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.brain import codex_bridge as B


class Limits(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(B, "LIMIT_FILE", Path(self.tmp.name) / "l.json"); self.p.start()

    def tearDown(self):
        self.p.stop(); self.tmp.cleanup()

    def rates(self, p_used, s_used, allowed=False):
        now = time.time()
        return {"ordinaryUsageAllowed": allowed, "rateLimits": {
            "primary": {"usedPercent": p_used, "windowDurationMins": 300, "resetsAt": int(now + 3600)},
            "secondary": {"usedPercent": s_used, "windowDurationMins": 10080, "resetsAt": int(now + 90000)}}}

    def test_weekly_limit_uses_real_reset(self):
        r = self.rates(0, 100); info = B._limit_from_rates(r)
        self.assertEqual(info["window"], "Wochenlimit"); self.assertTrue(info["verified"])
        self.assertEqual(info["until"], r["rateLimits"]["secondary"]["resetsAt"])

    def test_both_full_takes_later(self):
        r = self.rates(100, 100); self.assertEqual(B._limit_from_rates(r)["until"], r["rateLimits"]["secondary"]["resetsAt"])

    def test_allowed_means_no_limit(self):
        self.assertIsNone(B._limit_from_rates(self.rates(20, 50, allowed=True)))

    def test_text_and_clearing(self):
        B._save_limit(cleared=False, **B._limit_from_rates(self.rates(0, 100)))
        self.assertIn("Wochenlimit, laut ChatGPT wieder frei ab", B.limit_text())
        self.assertGreater(B.limited_until(), time.time())
        with mock.patch.object(B, "read_limits", mock.AsyncMock(return_value=self.rates(0, 10, allowed=True))):
            import asyncio; self.assertTrue(asyncio.run(B.verify_available()))
        self.assertEqual(B.limit_text(), ""); self.assertTrue(B.limit_info()["cleared"])

    def test_still_limited_after_window_keeps_limit(self):
        B._save_limit(until=time.time() - 10, window="Limit", verified=False, cleared=False)
        with mock.patch.object(B, "read_limits", mock.AsyncMock(return_value=self.rates(0, 100))):
            import asyncio; self.assertFalse(asyncio.run(B.verify_available()))
        self.assertGreater(B.limited_until(), time.time())
