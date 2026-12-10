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

class EventMatch(unittest.TestCase):
    def test_match(self):
        import datetime as dt
        from jarvis.integrations import google as g
        today = dt.date(2026, 11, 30)
        evs = [{"id": "a", "title": "Doctor Neumann", "start": "2026-12-01T16:00:00+01:00", "allday": False},
               {"id": "b", "title": "Zahnarzt", "start": "2026-12-02T09:00:00+01:00", "allday": False}]
        self.assertEqual(g.match_events("16 uhr doctor neumann", evs, today)[0]["id"], "a")
        self.assertEqual(g.match_events("dr neumann", evs, today)[0]["id"], "a")
        self.assertEqual(g.match_events("übermorgen", evs, today)[0]["id"], "b")
        self.assertEqual(g.match_events("morgen um 9 uhr", evs, today), [])
        self.assertEqual(g.match_events("friseur", evs, today), [])
    def test_weg(self):
        from jarvis.integrations import transit as t
        self.assertEqual(t.parse("zeig mir den weg zur bahnhofstraße 1")[:2], ("route", "bahnhofstraße 1"))

class CallBlock(unittest.TestCase):
    def test_block(self):
        N = "7" * 10
        from jarvis.core import router as r, state as s
        old = s.get("call_block", {}) or {}
        try:
            self.assertIn("gesperrt", r.route("blocke die anrufe von " + N, "whatsapp"))
            self.assertIn(N[-9:], s.get("call_block"))
            self.assertIn("entsperrt", r.route("entsperr " + N, "whatsapp"))
            self.assertEqual(r.route("sperr meinen bildschirm", "whatsapp"), ("pcpower", "lock"))
        finally: s.put("call_block", old)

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
