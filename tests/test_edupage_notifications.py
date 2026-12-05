import datetime as dt
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from jarvis.core import app, state
from jarvis.integrations import edupage, schoolhelp


def homework(event_id, **changes):
    values = {"event_id": event_id, "event_type": "EventType.HOMEWORK",
              "timestamp": dt.datetime.now(), "text": "Englisch: Arbeitsblatt",
              "additional_data": {"date": (dt.date.today() + dt.timedelta(days=2)).isoformat()}}
    return SimpleNamespace(**(values | changes))


class EduPageTimeline(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for override in (
            patch.object(edupage, "SEEN", Path(tmp.name) / "seen.json"),
            patch.object(edupage, "_timeline", None),
            patch.object(state, "F", Path(tmp.name) / "state.json"),
        ):
            override.start()
            self.addCleanup(override.stop)

    def test_new_homework_is_seen_without_a_new_login(self):
        session = Mock()
        session.get_notification_history.side_effect = [[], [homework(17)]]
        with patch.object(edupage, "client", return_value=session), \
                patch.object(edupage, "time", SimpleNamespace(monotonic=Mock(side_effect=[0, 0, 30, 300, 300, 301]))):
            self.assertEqual(edupage.poll_notifications(), [])
            self.assertEqual(edupage.poll_notifications(), [])
            tasks = edupage.poll_notifications()
            self.assertEqual(tasks[0]["key"], "ev:17")
            self.assertIn("Englisch", tasks[0]["text"])
            edupage.mark_seen(tasks)
            self.assertEqual(edupage.poll_notifications(), [])
        self.assertEqual(session.get_notification_history.call_count, 2)
        session.get_notifications.assert_not_called()

    def test_missing_due_date_does_not_stop_later_homework(self):
        due = dt.datetime.now() + dt.timedelta(days=2)
        events = [homework(1, additional_data={"date": "unknown"}),
                  homework(2, additional_data={}, event_time=due),
                  homework(3, is_done=True), homework(4, is_removed=True)]
        with patch.object(edupage, "notifications", return_value=events):
            tasks = edupage.poll_notifications()
            self.assertEqual([task["key"] for task in tasks], ["ev:1", "ev:2"])
            self.assertIsNone(tasks[0]["day"])
            self.assertEqual(schoolhelp.homework_items(), [(due.date(), events[1].text)])

    async def test_unavailable_message_can_be_retried_without_repeating_sent_task(self):
        items = [{"kind": "hausaufgabe", "key": "ev:1", "text": "Englisch", "day": None},
                 {"kind": "hausaufgabe", "key": "ev:2", "text": "Mathe", "day": None}]
        send = Mock(side_effect=[None, RuntimeError("offline"), None])

        def poll():
            return [item for item in items if item["key"] not in edupage._loadseen()]

        with patch.object(edupage, "poll_notifications", side_effect=poll), patch.object(app.notify, "text", send):
            await app.edu_poll()
            await app.edu_poll()
        self.assertEqual([call.args[0] for call in send.call_args_list],
                         ["🏫 Englisch", "🏫 Mathe", "🏫 Mathe"])
