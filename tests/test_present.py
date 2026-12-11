import unittest


class Present(unittest.TestCase):
    def test_only_numbers_no_private_content(self):
        from fastapi.testclient import TestClient
        from jarvis.core import app as A
        d = TestClient(A.app).get("/api/present").json()
        self.assertEqual(set(d), {"tests", "commits", "modules", "memory", "commands", "devices", "uptime_h", "mode"})
        for k, v in d.items():
            if k != "mode": self.assertIsInstance(v, (int, float), k)
        self.assertIn(d["mode"], ("cloud", "local"))
        self.assertGreater(d["tests"], 100)
