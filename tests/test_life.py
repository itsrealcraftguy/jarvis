"""Tests: Geld, Gesundheit, Follow-ups, PC-Ueberwachung, Tippfehler (ohne Netz)."""
import unittest
from unittest import mock

class Store:
    def __init__(self): self.d = {}
    def get(self, k, default=None): return self.d.get(k, default)
    def put(self, k, v): self.d[k] = v

class Life(unittest.TestCase):
    def setUp(self):
        from jarvis.integrations import life
        self.life = life; self.st = Store(); self.p = mock.patch.object(life, "state", self.st); self.p.start()
    def tearDown(self): self.p.stop()
    def test_money(self):
        L = self.life
        self.assertEqual(L.money_parse("hab 5 euro für döner ausgegeben"), ("add", -5.0, "döner"))
        self.assertEqual(L.money_parse("hab mir ein hoodie für 35,50 euro gekauft"), ("add", -35.5, "hoodie"))
        self.assertEqual(L.money_parse("hab 20 euro von oma bekommen")[1], 20.0)
        L.money(L.money_parse("hab 5 euro für döner ausgegeben")); L.money(L.money_parse("hab mir eine hose für 30 euro gekauft"))
        s = L.money(L.money_parse("wie viel hab ich diesen monat ausgegeben"))
        self.assertIn("35 Euro", s); self.assertIn("Kleidung", s)
        self.assertIsNone(L.money_parse("mach das licht an"))
    def test_health(self):
        L = self.life
        L.health(L.health_parse("hab 6 stunden geschlafen")); L.health(L.health_parse("war 30 minuten joggen"))
        s = L.health(L.health_parse("wie war meine woche beim sport"))
        self.assertIn("30 Minuten", s); self.assertIn("1 Nacht", s)
    def test_followup(self):
        L = self.life
        c = L.followup_parse("sag mir bescheid wenn max bis morgen nicht antwortet"); self.assertEqual(c[:2], ("add", "max"))
        with mock.patch("jarvis.integrations.whatsapp.resolve_name", return_value=("Max", "49111@s.whatsapp.net")):
            L.followup(c)
        sent = []
        with mock.patch("jarvis.core.notify.text", side_effect=sent.append):
            L.on_message({"name": "Jemand", "from": "49222@s.whatsapp.net", "text": "hi"}); self.assertEqual(len(self.st.get("followups")), 1)
            L.on_message({"name": "Max", "from": "49111@s.whatsapp.net", "text": "jo"})
        self.assertEqual(self.st.get("followups"), []); self.assertTrue(sent)

class PcMon(unittest.TestCase):
    def test_problems(self):
        from jarvis.integrations import pcmon
        i = {"cpu_temp": 40, "cpu_pct": 5, "ram_used_gb": 10.5, "ram_total_gb": 31, "gpu": {"temp": 91, "util": 99, "vram_used_mb": 9000, "vram_total_mb": 12000, "power_w": 220},
             "ssd": [{"temp": 40, "wear_pct": 10, "spare_pct": 100, "media_errors": 0}], "disks": [{"mount": "/", "free_gb": 5, "total_gb": 53}], "net": {"loss_pct": 0, "ping_ms": 15}}
        keys = [k for k, _ in pcmon.problems(i)]
        self.assertIn("gpu_temp", keys); self.assertIn("disk/", keys); self.assertNotIn("cpu_temp", keys)
        self.assertIn("10,5", pcmon.summary(i))

class Typos(unittest.TestCase):
    def test_nicht(self):
        from jarvis.core.router import fix_typos
        self.assertIn("nicht", fix_typos("er antwortet nicht"))
        self.assertEqual(fix_typos("mach das lciht an"), "mach das licht an")

class FollowImage(unittest.TestCase):
    def test_window(self):
        import time
        import jarvis.core.app as a
        a.LAST_MEDIA.update(img=("image/jpeg", "x"), img_t=time.time() - 60, img_what="ein Bild")
        img, note = a._follow_image("whatsapp"); self.assertTrue(img); self.assertIn("1 Minute", note)
        self.assertIsNone(a._follow_image("pc")[0])
        a.LAST_MEDIA["img_t"] = time.time() - 700; self.assertIsNone(a._follow_image("phone")[0])

class Greeted(unittest.TestCase):
    def test_self_greeted(self):
        import datetime as dt, time
        from jarvis.integrations import whatsapp as w
        class R:
            def __init__(self, d): self.d = d
            def json(self): return self.d
        mine = [{"chat": "49111@s.whatsapp.net", "name": "Max Test", "text": "Alles Gute zum Geburtstag 🎉", "ts": time.time()}]
        with mock.patch.object(w.httpx, "get", return_value=R(mine)), mock.patch("jarvis.core.state.get", return_value=[]):
            self.assertTrue(w.already_greeted("Max", dt.date.today()))
            self.assertFalse(w.already_greeted("Tom", dt.date.today()))

if __name__ == "__main__": unittest.main()
