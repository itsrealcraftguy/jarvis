import unittest
from jarvis.core import watchfeed


class WatchFeedTest(unittest.TestCase):
    def test_push_and_since(self):
        start = watchfeed.last_id()
        a = watchfeed.push("Server down https://x.y/z", urgent=True)
        b = watchfeed.push("Erinnerung: Mathe")
        got = watchfeed.since(start)
        self.assertEqual([i["id"] for i in got], [a, b])
        self.assertTrue(got[0]["urgent"]); self.assertEqual(got[0]["kind"], "alert")
        self.assertNotIn("https", got[0]["text"])
        self.assertEqual(watchfeed.since(b), [])

    def test_is_alert(self):
        self.assertTrue(watchfeed.is_alert("⚠️ Kern antwortet nicht.", True))
        self.assertFalse(watchfeed.is_alert("🧑‍💻 Chef, Codex hat eine Rückfrage", True))
        self.assertFalse(watchfeed.is_alert("⚠️ irgendwas", False))

    def test_keep_limit_and_empty(self):
        self.assertEqual(watchfeed.push("   "), 0)
        for i in range(watchfeed.KEEP + 5): watchfeed.push(f"m{i}")
        self.assertLessEqual(len(watchfeed.since(0)), watchfeed.KEEP)


if __name__ == "__main__":
    unittest.main()
