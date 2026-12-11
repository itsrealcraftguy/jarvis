import unittest

from jarvis.brain.codex_bridge import tool_flow


class ToolFlowTest(unittest.TestCase):
    def test_regions(self):
        self.assertEqual(tool_flow({"tool": "kalender_termine"})[0], "r:kalender")
        self.assertEqual(tool_flow({"tool": "gmail_suchen", "arguments": {"suche": "from:schule"}}), ("r:mails", "Werkzeug: Mails suchen „from:schule“"))
        self.assertEqual(tool_flow({"tool": "hausaufgaben"})[0], "r:schule")
        self.assertEqual(tool_flow({"tool": "pc_oeffnen"})[0], "y:PC")
        self.assertEqual(tool_flow({"type": "webSearch", "query": "Wetter"}), ("y:Web", "Werkzeug: Websuche „Wetter“"))
        self.assertEqual(tool_flow({"tool": "neu_unbekannt"})[0], "y:Werkzeug")


if __name__ == "__main__":
    unittest.main()
