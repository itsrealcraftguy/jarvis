import tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


class Mission(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    def test_pause_resume_cancel(self):
        from jarvis.core import mission, tasks
        state.put("tasks", [{"id": 1, "t": "Recherche A", "mode": "night", "status": "wartet", "created": time.time()},
                            {"id": 2, "t": "Recherche B", "mode": "night", "status": "läuft", "created": time.time(), "started": time.time()}])
        self.assertTrue(mission.act({"action": "task_pause", "id": 1})["ok"])
        self.assertEqual(tasks._all()[0]["status"], "pausiert")
        r = mission.act({"action": "task_pause", "id": 2}); self.assertFalse(r["ok"]); self.assertIn("nur abbrechen", r["msg"])
        self.assertTrue(mission.act({"action": "task_resume", "id": 1})["ok"]); self.assertEqual(tasks._all()[0]["status"], "wartet")
        self.assertIn("abgebrochen", mission.act({"action": "task_cancel", "id": 1})["msg"])
        with mock.patch("jarvis.core.mission._jobs", return_value=([], [])):
            o = mission.overview()
        self.assertEqual([t["id"] for t in o["tasks"]], [2, 1])                 # laufende zuerst

    def test_system_jobs_not_deletable(self):
        from jarvis.core import mission, scheduler
        job = mock.Mock(); job.func = lambda: None
        with mock.patch.object(scheduler, "sched", mock.Mock(get_job=mock.Mock(return_value=job))):
            r = mission.act({"action": "job_cancel", "id": "wawatch"})
        self.assertFalse(r["ok"]); job.remove.assert_not_called()

    def test_api_requires_key(self):
        from fastapi.testclient import TestClient
        from jarvis.core import app as A
        with mock.patch.dict("os.environ", {"DASH_KEY": "k" * 20}):
            self.assertEqual(TestClient(A.app).get("/api/mission").status_code, 401)
