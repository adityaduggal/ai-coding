import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WEB = {"WebSearch", "WebFetch"}
EDIT = {"Edit", "Write", "NotebookEdit"}
READ_ONLY = {"web-lookup", "Explore", "digest", "chores", "reviewer"}


class AgentsDataTest(unittest.TestCase):
    """The rules of docs/specs/agent-set.md for standards/agents.yml."""

    @classmethod
    def setUpClass(cls):
        cls.agents = yaml.safe_load((ROOT / "standards" / "agents.yml").read_text())["agents"]

    def each(self):
        for name, agent in self.agents.items():
            with self.subTest(agent=name):
                yield name, agent, set(agent["tools"])

    def test_agents_of_each_tier(self):
        tiers = {
            "small": {"web-lookup", "Explore", "digest", "chores", "patcher", "writer"},
            "mid": {"builder"},
            "large": {"thinker", "reviewer"},
        }
        for tier, names in tiers.items():
            self.assertEqual({n for n, agent in self.agents.items() if agent["tier"] == tier}, names)

    def test_no_text_names_the_removed_tier_agents(self):
        files = subprocess.run(
            ["git", "grep", "-lE", r"\bai-(small|mid|large)\b", "--", ".", ":!docs/specs", ":!tests"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(files.stdout, "")

    def test_values_are_known(self):
        for _, agent, tools in self.each():
            self.assertIn(agent["tier"], ("small", "mid", "large"))
            self.assertIn(agent["effort"], ("low", "medium", "high"))
            self.assertGreater(agent["max_turns"], 0)
            self.assertTrue(tools)

    def test_only_web_lookup_has_web_tools(self):
        for name, _, tools in self.each():
            self.assertEqual(bool(tools & WEB), name == "web-lookup")

    def test_no_agent_starts_agents(self):
        for _, _, tools in self.each():
            self.assertFalse(tools & {"Agent", "Task"})

    def test_read_only_agents_have_no_edit_tools(self):
        for name, _, tools in self.each():
            self.assertEqual(bool(tools & EDIT), name not in READ_ONLY)

    def test_small_agents_start_lean(self):
        for _, agent, tools in self.each():
            if agent["tier"] == "small":
                self.assertTrue(agent["omit_claude_md"])
                self.assertNotIn("Skill", tools)


if __name__ == "__main__":
    unittest.main()
