"""Zustand: parallele Schreiber verlieren nichts, kaputte Datei wird nie mit {} ueberschrieben."""
import json, multiprocessing as mp, tempfile, unittest
from pathlib import Path
from jarvis.core import state

def _w(path, n):
    from jarvis.core import state as s
    s.F = Path(path)
    for j in range(100): s.put(f"p{n}", j)

class State(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
    def tearDown(self): state.F = self.old; self.tmp.cleanup()
    def test_parallel(self):
        for i in range(10): state.put(f"k{i}", i)
        ps = [mp.Process(target=_w, args=(str(state.F), n)) for n in range(4)]; [p.start() for p in ps]; [p.join() for p in ps]
        d = json.loads(state.F.read_text()); self.assertEqual(len(d), 14); self.assertTrue(all(d[f"p{n}"] == 99 for n in range(4)))
    def test_kaputt_nicht_ueberschreiben(self):
        for i in range(5): state.put(f"k{i}", i)
        (state.F.parent / (state.F.name + ".bak00")).write_text(state.F.read_text())
        state.F.write_text("{kaputt")
        state.put("neu", 1); d = json.loads(state.F.read_text())
        self.assertEqual(d["k4"], 4); self.assertEqual(d["neu"], 1)

if __name__ == "__main__": unittest.main()
