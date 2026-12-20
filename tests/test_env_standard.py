import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VARIABLES = [
    "BENCH_PATH",
    "SITE",
    "FRAPPE_MAJOR",
    "PYTHON_VERSION",
    "NODE_VERSION",
    "GH_REPO",
    "GIT_REMOTE",
    "BASE_BRANCH",
]


class EnvStandardTest(unittest.TestCase):
    def test_example_has_every_variable(self):
        text = (ROOT / ".env.example").read_text()
        names = re.findall(r"^([A-Z_]+)=\S+$", text, re.M)
        self.assertEqual(names, VARIABLES)

    def test_standard_lists_every_variable(self):
        text = (ROOT / "standards" / "env.md").read_text()
        for name in VARIABLES:
            self.assertIn(f"`{name}`", text, name)

    def test_standard_says_env_is_ignored_and_not_secret(self):
        text = (ROOT / "standards" / "env.md").read_text()
        self.assertIn("git-ignored", text)
        self.assertIn("none are secret", text.lower())

    def test_env_file_is_git_ignored(self):
        result = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=ROOT)
        self.assertEqual(result.returncode, 0)

    def test_agents_md_links_the_standard(self):
        self.assertIn("standards/env.md", (ROOT / "AGENTS.md").read_text())

    def test_rule_and_hint_rows_have_a_written_reason(self):
        text = (ROOT / "standards" / "env.md").read_text()
        rows = re.findall(r"^\| (\d+) \|.*\| (rule|hint) \|$", text, re.M)
        self.assertTrue(rows)
        for number, kind in rows:
            self.assertRegex(text, rf"(?m)^- \*\*Row {number}\*\*", f"row {number} ({kind}) has no reason")


if __name__ == "__main__":
    unittest.main()
