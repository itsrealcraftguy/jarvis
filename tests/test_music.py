"""Musikverlauf: mitschreiben ohne Doppelte, Zusammenfassung."""
import unittest
from unittest import mock

class MusicLog(unittest.TestCase):
    def test_log_and_summary(self):
        from jarvis.integrations import musiclog as M
        st = {}
        with mock.patch.object(M.state, "get", side_effect=lambda k, d=None: st.get(k, d)), mock.patch.object(M.state, "put", side_effect=lambda k, v: st.__setitem__(k, v)):
            self.assertIn("noch keine Musik", M.summary())
            M.add("Alan Walker", "Faded"); M.add("Alan Walker", "Faded")          # derselbe Song laeuft noch -> nur einmal
            M.add("Jim Yosef", "Firefly"); M.add("Alan Walker", "Alone")
            self.assertEqual(len(st["music_log"]), 3)
            s = M.summary(); self.assertIn("Alan Walker (2x)", s); self.assertIn("Firefly", s)

class Playlists(unittest.TestCase):
    def test_match(self):
        from jarvis.integrations import playlists as P
        st = {"my_playlists": {"Fav Music": "spotify:playlist:x", "Gym": "spotify:playlist:y"}}
        with mock.patch.object(P.state, "get", side_effect=lambda k, d=None: st.get(k, d)):
            self.assertEqual(P.match("meine playlist fae faf music")[0], "Fav Music")
            self.assertIsNone(P.match("komplett anderes zeug xyz"))

if __name__ == "__main__": unittest.main()
