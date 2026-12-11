import unittest

from jarvis.core import honesty


class HonestyTest(unittest.TestCase):
    def test_false_claims(self):
        self.assertIn("Termin eingetragen", honesty.check("Alles klar, ich habe den Termin für Freitag eingetragen.", []))
        self.assertIn("verschickt", honesty.check("Ich habe die Nachricht an Mama geschickt.", ["gmail_suchen"]))
        self.assertIn("geöffnet", honesty.check("Ich hab Spotify auf dem PC geöffnet.", []))

    def test_true_claims_and_harmless(self):
        self.assertIsNone(honesty.check("Ich habe den Termin eingetragen.", ["kalender_eintragen"]))
        self.assertIsNone(honesty.check("Ich habe Spotify geöffnet.", ["pc_oeffnen"]))
        self.assertIsNone(honesty.check("Ich habe den Termin noch nicht eingetragen – soll ich?", []))
        self.assertIsNone(honesty.check("Der Termin ist am Freitag eingetragen.", []))         # keine Ich-Aussage
        self.assertIsNone(honesty.check("Ich habe nachgesehen: nichts Neues.", []))
        self.assertIsNone(honesty.check("Ich habe den Termin eingetragen.", None))             # Werkzeuge unbekannt


if __name__ == "__main__":
    unittest.main()
