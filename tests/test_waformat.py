import unittest

from jarvis.core.waformat import wa


class WaTest(unittest.TestCase):
    def test_bold_headers_tables(self):
        self.assertEqual(wa("Ich würde **Kontakte mit kräftigem Blau** machen."), "Ich würde *Kontakte mit kräftigem Blau* machen.")
        self.assertEqual(wa("**App Store sind bestätigt.** Rest"), "*App Store sind bestätigt.* Rest")
        self.assertEqual(wa("### Mails\n| A | B |\n|---|---|\n| **x** | y |"), "*Mails*\n• A – B\n• *x* – y")
        self.assertEqual(wa("** leer **"), "*leer*")
        self.assertEqual(wa("Normal *schon fett* bleibt"), "Normal *schon fett* bleibt")
        self.assertEqual(wa("Preis 5 | 6"), "Preis 5 | 6")


if __name__ == "__main__":
    unittest.main()
