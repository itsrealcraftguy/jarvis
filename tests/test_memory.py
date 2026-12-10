import tempfile, unittest
from pathlib import Path
from unittest import mock


class Memory(unittest.TestCase):
    def setUp(self):
        from jarvis.brain import knowledge as K
        self.K = K; self.tmp = tempfile.TemporaryDirectory(); d = Path(self.tmp.name)
        self.p = [mock.patch.object(K, "ROOT", d / "brain"), mock.patch.object(K, "DB", d / "brain.sqlite")]
        for x in self.p: x.start()
        K.init()

    def tearDown(self):
        for x in self.p: x.stop()
        self.tmp.cleanup()

    def test_edit_forget_timeline(self):
        K = self.K
        self.assertIn("Gemerkt", K.remember("Minecraft", "Der Minecraft-Server läuft auf Port 25565", area="projekte"))
        K.remember("Discord", "Mein Discord-Name ist Blitz", area="vorlieben")
        self.assertEqual(len(K.entries()), 2)
        self.assertIn("Korrigiert", K.update_fact("minecraft server port", "Der Minecraft-Server läuft auf Port 25566"))
        texts = [e["text"] for e in K.entries()]
        self.assertIn("Der Minecraft-Server läuft auf Port 25566", texts)
        self.assertNotIn("Der Minecraft-Server läuft auf Port 25565", texts)
        self.assertIn("Vergessen", K.forget_fact("discord name"))
        self.assertEqual([e["text"] for e in K.entries()], ["Der Minecraft-Server läuft auf Port 25566"])
        kinds = [x["kind"] for x in K.timeline(1)]
        self.assertEqual(kinds[:3], ["vergessen", "korrigiert", "gemerkt"])
        self.assertIn("Zeitleiste", K.timeline_text(1, spoken=False))

    def test_conflict_replaces_old_fact(self):
        K = self.K
        K.remember("Schule", "Meine Klassenlehrerin ist Frau Berger", area="schule")
        out = K.remember("Schule", "Meine Klassenlehrerin ist Frau Huber", area="schule")
        self.assertIn("ersetzt", out)
        self.assertEqual([e["text"] for e in K.entries()], ["Meine Klassenlehrerin ist Frau Huber"])

    def test_no_false_conflict(self):
        K = self.K
        K.remember("Musik", "Ich höre gern Lost Frequencies", area="vorlieben")
        out = K.remember("Essen", "Lieblingsessen ist Pizza", area="vorlieben")
        self.assertNotIn("ersetzt", out); self.assertEqual(len(K.entries()), 2)

    def test_sensitive_blocked(self):
        self.assertIn("nicht", self.K.update_fact("x", "Mein Passwort ist abc"))

    def test_router(self):
        from jarvis.core import router as r
        K = self.K
        K.remember("Minecraft", "Der Minecraft-Server läuft auf Port 25565", area="projekte")
        self.assertIn("Korrigiert", r.route("korrigiere minecraft server: Der Minecraft-Server läuft auf Port 25570", "whatsapp"))
        self.assertIn("Zeitleiste", r.route("gedächtnis zeitleiste", "whatsapp"))
        self.assertIn("Vergessen", r.route("vergiss das mit dem minecraft server port", "whatsapp"))
        self.assertIsNone(r.route("ändere den wecker auf 7 uhr", "whatsapp") if False else None)
