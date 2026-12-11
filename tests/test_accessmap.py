import time, unittest

from jarvis.core import accessmap, state


class AccessMapTest(unittest.TestCase):
    def test_collect(self):
        state.put("web_sessions", {"h": {"until": time.time() + 600}}); state.put("watch_seen", time.time())
        rows = {r["way"]: r for r in accessmap.collect({"pc": object()})}
        self.assertTrue(rows["Web-Zugang (fremde Computer)"]["active"]); self.assertIn("1 Sitzung", rows["Web-Zugang (fremde Computer)"]["detail"])
        self.assertTrue(rows["Galaxy Watch"]["active"]); self.assertTrue(rows["PC-Agent"]["active"]); self.assertFalse(rows["Echo Show"]["active"])
        t = accessmap.text({})
        self.assertIn("Zugänge zu mir", t); self.assertIn("Web-Sitzungen beenden", t)
        state.put("web_sessions", {})

    def test_no_secrets(self):
        import os
        os.environ["OWNER_MOBILE"] = "0151000000"
        self.assertNotIn("0151000000", accessmap.text({}))


if __name__ == "__main__":
    unittest.main()
