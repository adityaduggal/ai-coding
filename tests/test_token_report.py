import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "token-report.py"


def skill(path, name, description, extra=""):
    path.mkdir(parents=True, exist_ok=True)
    (path / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n{extra}---\n\n" + "body " * 500
    )


class TokenReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.repo = base / "repo"
        (self.home / ".claude").mkdir(parents=True)
        self.repo.mkdir()
        (self.repo / "AGENTS.md").write_text("a" * 400)
        (self.repo / "CLAUDE.md").write_text("@AGENTS.md\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_report(self, *args):
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo), "--json", *args],
            capture_output=True,
            text=True,
            env=env,
        )
        return result, (json.loads(result.stdout) if result.stdout.startswith("{") else None)

    def test_counts_imported_agent_file_once(self):
        _, data = self.run_report("--repo-only")
        self.assertEqual(data["components"]["agent files"], 100 + 3)

    def test_skill_counts_only_frontmatter(self):
        skill(self.repo / ".claude" / "skills" / "demo", "demo", "d" * 40)
        _, data = self.run_report("--repo-only")
        self.assertLess(data["components"]["skills"], 30)
        self.assertGreater(data["components"]["skills"], 10)

    def test_user_invoked_skill_counts_zero(self):
        skill(
            self.repo / ".claude" / "skills" / "heavy", "heavy", "d" * 40, "disable-model-invocation: true\n"
        )
        _, data = self.run_report("--repo-only")
        self.assertEqual(data["components"]["skills"], 0)

    def test_repo_only_skips_home(self):
        skill(self.home / ".claude" / "skills" / "user", "user", "u" * 400)
        _, repo_only = self.run_report("--repo-only")
        _, full = self.run_report()
        self.assertEqual(repo_only["components"]["skills"], 0)
        self.assertGreater(full["components"]["skills"], 100)

    def test_enabled_plugin_counts_and_disabled_does_not(self):
        for name, enabled in (("on", True), ("off", False)):
            root = self.home / "plugins" / name
            skill(root / "skills" / "s", "s", "p" * 400)
            (root / "agents").mkdir(parents=True)
            (root / "agents" / "a.md").write_text("---\nname: a\ndescription: " + "q" * 400 + "\n---\nbody\n")
        plugins = self.home / ".claude" / "plugins"
        plugins.mkdir()
        (plugins / "installed_plugins.json").write_text(
            json.dumps(
                {
                    "plugins": {
                        "on@m": [{"installPath": str(self.home / "plugins" / "on")}],
                        "off@m": [{"installPath": str(self.home / "plugins" / "off")}],
                    }
                }
            )
        )
        (self.home / ".claude" / "settings.json").write_text(
            json.dumps({"enabledPlugins": {"on@m": True, "off@m": True}})
        )
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude" / "settings.json").write_text(json.dumps({"enabledPlugins": {"off@m": False}}))
        _, data = self.run_report()
        self.assertIn("plugin on@m", data["components"])
        self.assertNotIn("plugin off@m", data["components"])
        self.assertGreater(data["components"]["plugin on@m"], 200)

    def test_counts_the_name_and_description_of_user_agents(self):
        agents = self.home / ".claude" / "agents"
        agents.mkdir(parents=True)
        (agents / "a.md").write_text("---\nname: abcd\ndescription: %s\n---\nprompt\n" % ("x" * 36))
        self.assertEqual(self.run_report()[1]["components"]["agents"], 10)
        self.assertNotIn("agents", self.run_report("--repo-only")[1]["components"])

    def test_flags_description_over_1024_characters(self):
        skill(self.repo / ".claude" / "skills" / "long", "long", "d" * 1025)
        skill(self.repo / ".claude" / "skills" / "full", "full", "d" * 1024)
        result, data = self.run_report("--repo-only")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(data["long_descriptions"]), 1)
        self.assertIn("long/SKILL.md", data["long_descriptions"][0])
        self.assertIn("1025", data["long_descriptions"][0])
        text = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo), "--repo-only"], capture_output=True, text=True
        ).stdout
        self.assertIn("1025 characters", text)

    def test_budget_gate(self):
        result, _ = self.run_report("--repo-only", "--max", "50")
        self.assertEqual(result.returncode, 1)
        result, _ = self.run_report("--repo-only", "--max", "5000")
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
