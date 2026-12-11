import unittest

from jarvis.phone import voicemail as vm


class VoicemailTest(unittest.TestCase):
    def setUp(self):
        vm._save([]); vm.set_enabled(True)

    def test_save_and_listen(self):
        self.assertIn("nichts", vm.handle("was ist auf dem anrufbeantworter"))
        e = vm.save("0151 000000", "Hallo, hier ist die Werkstatt, das Auto ist fertig.", 6.2)
        self.assertIn("Werkstatt", vm.notice(e))
        r = vm.handle("was ist auf dem anrufbeantworter")
        self.assertIn("1 neue Nachricht ", r); self.assertIn("Werkstatt", r)
        self.assertIn("Keine neuen", vm.handle("hör den anrufbeantworter ab"))

    def test_toggle(self):
        self.assertIn("aus", vm.handle("schalte den anrufbeantworter aus"))
        self.assertFalse(vm.enabled())
        self.assertIn("ausgeschaltet", vm.handle("was ist auf dem anrufbeantworter"))
        self.assertIn("an", vm.handle("anrufbeantworter an"))
        self.assertTrue(vm.enabled())

    def test_delete_and_unrelated(self):
        vm.save("x", "y", 3)
        self.assertIn("leer", vm.handle("lösch den anrufbeantworter"))
        self.assertEqual(vm.recent(), [])
        self.assertIsNone(vm.handle("mach das licht an"))

    def test_test_mode_once(self):
        self.assertFalse(vm.take_test())
        self.assertIn("Testmodus", vm.handle("teste den anrufbeantworter"))
        self.assertTrue(vm.take_test()); self.assertFalse(vm.take_test())

    def test_beep(self):
        b = vm.beep_pcm()
        self.assertEqual(len(b), int(vm.SR * 0.35) * 2)


if __name__ == "__main__":
    unittest.main()
