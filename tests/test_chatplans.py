import unittest

from jarvis.core import state
from jarvis.integrations import chatplans as C


class ChatPlanTest(unittest.TestCase):
    def setUp(self): state.put("chatplan_allow", {}); state.put("chatplan_seen", {})

    def test_is_plan(self):
        self.assertTrue(C.is_plan("Lass uns Samstag um 15 Uhr zocken"))
        self.assertTrue(C.is_plan("Kommst du morgen mit ins Kino?"))
        self.assertTrue(C.is_plan("Treffen wir uns am 14.12.?"))
        self.assertFalse(C.is_plan("Haha ja voll"))
        self.assertFalse(C.is_plan("Morgen ist Mathe"))                # Zeit ohne Plan
        self.assertFalse(C.is_plan("Samstag kann ich leider nicht zocken"))

    def test_only_allowed_and_once(self):
        items = [{"chat": "a", "name": "Max", "text": "Lass uns morgen zocken", "ts": 1},
                 {"chat": "b", "name": "Lena", "text": "Treffen wir uns Freitag?", "ts": 2}]
        self.assertEqual(C.scan(items), [])                             # nichts freigegeben -> nichts
        self.assertIn("Freigegeben", C.handle("gib den chat mit max für pläne frei", "Gib den Chat mit Max für Pläne frei"))
        found = C.scan(items)
        self.assertEqual([f["chat"] for f in found], ["Max"])
        self.assertEqual(C.scan(items), [])                             # nicht doppelt
        self.assertIn("Max", C.notice(found)); self.assertIn("Soll ich", C.notice(found))
        self.assertIn("Max", C.handle("welche chats sind freigegeben", "x"))
        self.assertIn("nicht mehr", C.handle("chat mit max nicht mehr prüfen", "x"))
        self.assertIsNone(C.handle("mach das licht an", "x"))


if __name__ == "__main__":
    unittest.main()
