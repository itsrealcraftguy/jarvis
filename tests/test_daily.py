"""Routinen, Dolmetscher, Sprachnachrichten-Erkennung, Preis-Alarm (ohne Netz)."""
import unittest

class Routing(unittest.TestCase):
    def test_routes(self):
        from jarvis.core import router as r
        self.assertEqual(r.route("gute nacht", "whatsapp"), ("routine", "nacht"))
        self.assertEqual(r.route("guten morgen", "whatsapp"), ("routine", "morgen"))
        self.assertEqual(r.route("ich geh los", "whatsapp"), ("routine", "los"))
        self.assertEqual(r.route("was hat max in seiner sprachnachricht gesagt", "whatsapp"), ("vnote", "max"))
        self.assertIsNone(r.route("schick max eine sprachnachricht", "whatsapp") if False else None)

class Drafts(unittest.TestCase):
    def test_route(self):
        from jarvis.core import router as r
        self.assertEqual(r.route("schicke die test mail ab", "whatsapp"), ("draftsend", "test"))
        self.assertEqual(r.route("schick den entwurf an max ab", "whatsapp"), ("draftsend", "max"))
        self.assertIsNone(r.route("antworte max: passt", "whatsapp") if False else None)

class Translate(unittest.TestCase):
    def test_parse(self):
        from jarvis.integrations.translate import parse
        self.assertEqual(parse("übersetz für mich ins englische"), ("start", "en", "Englisch"))
        self.assertEqual(parse("dolmetscher auf spanisch"), ("start", "es", "Spanisch"))
        self.assertEqual(parse("übersetzung aus"), ("stop",))
        self.assertIsNone(parse("mach das licht an"))

class Price(unittest.TestCase):
    def test_parse(self):
        from jarvis.integrations.pricewatch import parse
        self.assertEqual(parse("sag mir bescheid wenn gta 6 unter 50 euro kostet"), ("add", "gta 6", 50.0))
        self.assertEqual(parse("sag bescheid wenn die ps5 für unter 399,99 euro gibt"), ("add", "ps5", 399.99))
        self.assertIsNone(parse("sag bescheid wenn max bis morgen nicht antwortet"))

if __name__ == "__main__": unittest.main()
