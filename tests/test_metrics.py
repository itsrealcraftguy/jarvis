import unittest

from jarvis.brain import metrics


class MetricsTest(unittest.TestCase):
    def test_real_and_estimated(self):
        m = metrics.record("vm", "qwen2.5-3b", 4.0, tokens=80, tps=20.0)
        self.assertEqual(m["tps"], 20.0); self.assertFalse(m["estimated"])
        e = metrics.record("chatgpt", "gpt", 3.0, first_s=1.0, chars=380)
        self.assertTrue(e["estimated"]); self.assertEqual(e["tokens"], 100); self.assertAlmostEqual(e["tps"], 50.0, places=1)
        self.assertEqual(metrics.last()["backend"], "chatgpt")
        s = metrics.summary()
        self.assertIn("vm", s["backends"]); self.assertIn("chatgpt", s["backends"])
        self.assertIn("ChatGPT", metrics.text())

    def test_short_answer_no_negative(self):
        m = metrics.record("pc", "qwen3-8b", 1.0, first_s=0.95, chars=40)
        self.assertGreater(m["tps"], 0)


if __name__ == "__main__":
    unittest.main()
