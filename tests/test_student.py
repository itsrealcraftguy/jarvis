"""Bus & Bahn (nur Erkennung, ohne Netz), Noten, Lernmodus."""
import tempfile, unittest
from pathlib import Path
from jarvis.core import state

class Transit(unittest.TestCase):
    def test_parse(self):
        from jarvis.integrations.transit import parse
        self.assertEqual(parse("wann fährt die nächste s-bahn")[:2], ("dep", ""))
        self.assertEqual(parse("wann fährt der nächste bus ab kirche")[1], "kirche")
        self.assertEqual(parse("wie komm ich zu oma und opa")[:2], ("route", "oma und opa"))
        x = parse("wann muss ich los zu oma und opa, ich will morgen um 15 uhr da sein"); self.assertEqual((x[0], x[2], x[3]), ("leave", 15, 0))
        self.assertIsNone(parse("wie komm ich mit dem fahrrad zur schule"))
        self.assertIsNone(parse("mach das licht an"))

class Student(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
    def tearDown(self): state.F = self.old; self.tmp.cleanup()
    def test_grades(self):
        from jarvis.integrations import student as S
        S.grades(S.grades_parse("hab in mathe eine 2 geschrieben"))
        S.grades(S.grades_parse("in mathe hab ich ne 4 in der schulaufgabe"))
        self.assertIn("3,33", S.grades(S.grades_parse("wie steh ich in mathe")))     # (2 + 4*2) / 3
        self.assertEqual(S.grades_parse("ich hab eine 1- in englisch bekommen")[1:3], ("Englisch", 1.25))
        self.assertIsNone(S.grades_parse("ich hab 2 euro für döner ausgegeben"))
    def test_learn(self):
        from jarvis.integrations import student as S
        self.assertEqual(S.learn_parse("lernmodus 30 minuten mathe"), ("start", 30, "Mathe"))
        self.assertEqual(S.learn_parse("lernmodus aus"), ("stop",))
        S.learn_log(25, "Mathe"); S.learn_log(1, "")
        s = S.learn_stats(); self.assertIn("26 Minuten", s); self.assertIn("Mathe 25", s)

if __name__ == "__main__": unittest.main()
