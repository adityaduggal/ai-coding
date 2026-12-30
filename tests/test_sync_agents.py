import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "sync-agents.py"


class SyncAgentsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "agents"

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args):
        env = dict(os.environ, SYNC_AGENTS_DIR=str(self.dir))
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)

    def test_writes_one_agent_for_each_tier_with_the_model_from_models_yml(self):
        self.assertEqual(self.run_script().returncode, 0)
        for tier, model in (
            ("large", "claude-opus-5-6"),
            ("mid", "claude-sonnet-5-6"),
            ("small", "claude-haiku-5-5"),
        ):
            text = (self.dir / ("ai-%s.md" % tier)).read_text()
            self.assertIn("name: ai-%s\n" % tier, text)
            self.assertIn("model: %s\n" % model, text)

    def test_agent_does_one_task_and_does_not_commit_without_approval(self):
        self.run_script()
        text = (self.dir / "ai-mid.md").read_text()
        self.assertIn("Do one task of one issue.", text)
        self.assertIn("Do not commit unless the prompt says that the user approved this commit.", text)
        self.assertIn("10 lines or less", text)

    def test_check_fails_until_synced_then_passes(self):
        self.assertEqual(self.run_script("--check").returncode, 1)
        self.run_script()
        self.assertEqual(self.run_script("--check").returncode, 0)

    def test_changed_file_is_rewritten_and_other_files_stay(self):
        self.run_script()
        (self.dir / "ai-mid.md").write_text("changed")
        (self.dir / "mine.md").write_text("mine")
        self.assertEqual(self.run_script("--check").returncode, 1)
        self.run_script()
        self.assertEqual(self.run_script("--check").returncode, 0)
        self.assertEqual((self.dir / "mine.md").read_text(), "mine")

    def test_removes_its_own_file_that_is_no_longer_in_the_data(self):
        self.run_script()
        old, mine = self.dir / "old-agent.md", self.dir / "mine.md"
        old.write_text(
            "---\nname: old-agent\n---\n<!-- Written by scripts/sync-agents.py from x. Do not edit. -->\n"
        )
        mine.write_text("My notes on scripts/sync-agents.py.\n")
        check = self.run_script("--check")
        self.assertEqual(check.returncode, 1)
        self.assertIn("old-agent.md", check.stdout)
        self.assertTrue(old.is_file())
        self.assertIn("removed old-agent.md", self.run_script().stdout)
        self.assertFalse(old.exists())
        self.assertTrue(mine.is_file())
        self.assertEqual(self.run_script("--check").returncode, 0)

    def test_check_changes_nothing(self):
        self.run_script("--check")
        self.assertFalse(self.dir.exists())

    def test_hook_writes_and_names_the_subagents_in_one_line(self):
        result = self.run_script("--hook")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(result.stdout.strip().splitlines()), 1)
        self.assertIn("ai-large", result.stdout)
        self.assertTrue((self.dir / "ai-small.md").is_file())

    def test_web_lookup_runs_on_haiku_with_only_the_web_tools(self):
        self.run_script()
        header = yaml.safe_load((self.dir / "web-lookup.md").read_text().split("---\n")[1])
        self.assertEqual(header.pop("name"), "web-lookup")
        self.assertIn("web", header.pop("description").lower())
        self.assertEqual(
            header,
            {
                "model": "claude-haiku-5-5",
                "effort": "low",
                "tools": "WebSearch, WebFetch",
                "maxTurns": 15,
                "omitClaudeMd": True,
            },
        )

    def test_hook_names_web_lookup(self):
        self.assertIn("web-lookup", self.run_script("--hook").stdout)

    def test_hook_exits_0_when_the_directory_cannot_be_written(self):
        self.dir.parent.joinpath("agents").write_text("a file, not a directory")
        self.assertEqual(self.run_script("--hook").returncode, 0)


if __name__ == "__main__":
    unittest.main()
