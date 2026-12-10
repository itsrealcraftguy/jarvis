import unittest
from unittest.mock import AsyncMock

from jarvis.brain import codex_bridge as bridge


class CodexEvents(unittest.IsolatedAsyncioTestCase):
    async def test_only_final_answer_is_spoken_and_tool_progress_is_forwarded(self):
        def event(method, **params):
            return {"method": method, "params": params}

        commentary = {"type": "agentMessage", "id": "c", "phase": "commentary", "text": "Intern."}
        answer = {"type": "agentMessage", "id": "a", "phase": "final_answer",
                  "text": "Der Rechner ist bereit. Alles läuft, Chef."}
        server = AsyncMock()
        server.events = [event("item/started", item=commentary)]
        server.receive.side_effect = [
            event("item/agentMessage/delta", itemId="c", delta="Intern. "),
            event("item/completed", item=commentary),
            event("item/started", item={"type": "mcpToolCall", "tool": "pc_status"}),
            event("item/started", item=answer),
            event("item/agentMessage/delta", itemId="a", delta="Der Rechner ist bere"),
            event("item/agentMessage/delta", itemId="a", delta="it. Alles läuft, Chef."),
            event("item/completed", item=answer),
            event("turn/completed", turn={"status": "completed"}),
        ]
        sentence = AsyncMock()
        tool = AsyncMock()
        self.assertEqual(await bridge._read_turn(server, sentence, tool), answer["text"])
        self.assertEqual([call.args[0] for call in sentence.await_args_list],
                         ["Der Rechner ist bereit.", "Alles läuft, Chef."])
        tool.assert_awaited_once_with("pc_status")

    async def test_failed_turn_is_not_reported_as_success(self):
        server = AsyncMock()
        server.events = []
        server.receive.return_value = {"method": "turn/completed", "params": {
            "turn": {"status": "failed", "error": {"codexErrorInfo": "unauthorized"}}
        }}
        with self.assertRaisesRegex(RuntimeError, "unauthorized"):
            await bridge._read_turn(server, None, None)
