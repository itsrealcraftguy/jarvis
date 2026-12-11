import asyncio, unittest
from unittest.mock import AsyncMock, patch

from jarvis.agents import permissions as P, team
from jarvis.agents.specialists import AGENTS
from jarvis.core import state


class PermTest(unittest.TestCase):
    def setUp(self): state.put("agent_off", []); state.put("agent_runs", [])

    def test_caps_fixed_and_no_dangerous(self):
        for k, a in AGENTS.items():
            self.assertEqual(a.caps, P.AGENT_CAPS[k])
            self.assertTrue(a.caps <= set(P.CAPS))
        self.assertTrue(P.allowed("research", "web")); self.assertFalse(P.allowed("mail", "web"))
        with self.assertRaises(PermissionError): P.require("memory", "mail_read")

    def test_toggle(self):
        self.assertIn("aus", team.handle("mail-agent aus", "Mail-Agent aus"))
        self.assertFalse(P.enabled("mail")); self.assertFalse(P.allowed("mail", "mail_read"))
        self.assertIn("abgeschaltet", team.start("x prüfen", "mail"))
        team.handle("mail-agent an", "Mail-Agent an"); self.assertTrue(P.enabled("mail"))


class PlanTest(unittest.TestCase):
    def setUp(self): state.put("agent_off", [])

    def test_parse_plan_filters(self):
        txt = 'Klar: {"steps":[{"agent":"mail","task":"a"},{"agent":"hacker","task":"b"},{"agent":"mail","task":"c"},{"agent":"research","task":"d"}]}'
        self.assertEqual([s["agent"] for s in team.parse_plan(txt, "x")], ["mail", "research"])
        self.assertEqual(team.parse_plan("kein json", "Was kostet eine RTX 5080?")[0]["agent"], "research")

    def test_keyword_plan(self):
        ks = [s["agent"] for s in team.keyword_plan("Welche Mails und Termine habe ich diese Woche?")]
        self.assertIn("mail", ks); self.assertIn("calendar", ks)


class RunTest(unittest.TestCase):
    def setUp(self): state.put("agent_off", []); state.put("agent_runs", [])

    def test_team_run_end_to_end(self):
        async def go():
            async def fake_llm(prompt, system, web=False, timeout=120):
                if "Teamleiter" in system: return '{"steps":[{"agent":"memory","task":"was weißt du"},{"agent":"research","task":"neu"}]}'
                if "Fasse" in system: return "Fazit: alles gut."
                return "Teilergebnis " + ("web" if web else "lokal")
            with patch.object(team, "_llm", side_effect=fake_llm), patch.object(AGENTS["memory"], "gather", AsyncMock(return_value="Daten")), \
                 patch.object(team, "_deliver") as deliver:
                msg = team.start("Was gibt es Neues zu meinem Projekt?")
                self.assertIn("Auftrag 1", msg)
                await asyncio.wait_for(team._TASKS[1], 5)
                r = team.recent(1)[0]
                self.assertEqual(r["status"], "fertig"); self.assertEqual(r["result"], "Fazit: alles gut.")
                self.assertEqual([s["status"] for s in r["steps"]], ["fertig", "fertig"])
                self.assertIn("web", r["steps"][1]["result"])       # nur Recherche bekommt Websuche
                self.assertIn("lokal", r["steps"][0]["result"])
                deliver.assert_called_once()
        asyncio.run(go())

    def test_agent_error_is_reported(self):
        async def go():
            with patch.object(team, "_llm", AsyncMock(side_effect=RuntimeError("chatgpt_unavailable"))), patch.object(team, "_deliver") as deliver:
                team.start("Mail-Agent-Test", "research")
                await asyncio.wait_for(team._TASKS[1], 5)
                r = team.recent(1)[0]
                self.assertEqual(r["steps"][0]["status"], "fehler")
                deliver.assert_called_once()
        asyncio.run(go())

    def test_wa_format(self):
        md = "### Mails\n| Absender | Betreff |\n|---|---|\n| **A** | Rechnung |\n- **wichtig**: ja"
        self.assertEqual(team.wa_format(md), "*Mails*\n• Absender – Betreff\n• *A* – Rechnung\n- *wichtig*: ja")

    def test_handle_routing(self):
        self.assertIn("Mein Team", team.handle("welche agenten hast du", "Welche Agenten hast du"))
        self.assertIsNone(team.handle("mach das licht an", "Mach das Licht an"))
        self.assertIn("noch keinen", team.handle("was machen die agenten", "Was machen die Agenten"))


if __name__ == "__main__":
    unittest.main()
