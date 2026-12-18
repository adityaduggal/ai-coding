import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "commit-summary.py"


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class CommitSummaryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        for args in (("init", "-q"), ("config", "user.email", "t@example.com"), ("config", "user.name", "t")):
            git(self.repo, *args)
        (self.repo / "a.py").write_text("one\ntwo\n")
        (self.repo / "b.py").write_text("keep\n")
        (self.repo / "old.py").write_text("x = 1\ny = 2\nz = 3\nw = 4\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "init")

    def tearDown(self):
        self.tmp.cleanup()

    def summary(self):
        return subprocess.run([sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True)

    def test_lists_changed_added_deleted_and_renamed_with_line_counts(self):
        (self.repo / "a.py").write_text("one\ntwo\nthree\n")
        (self.repo / "new.py").write_text("n\n")
        git(self.repo, "rm", "-q", "b.py")
        git(self.repo, "mv", "old.py", "newer.py")
        git(self.repo, "add", "-A")
        result = self.summary()
        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        self.assertIn("Changed (1):", out)
        self.assertIn("a.py (+1 -0)", out)
        self.assertIn("Added (1):", out)
        self.assertIn("new.py (+1 -0)", out)
        self.assertIn("Deleted (1):", out)
        self.assertIn("b.py", out)
        self.assertIn("Renamed (1):", out)
        self.assertIn("old.py -> newer.py", out)

    def test_omits_empty_groups(self):
        (self.repo / "a.py").write_text("changed\n")
        git(self.repo, "add", "-A")
        out = self.summary().stdout
        self.assertNotIn("Added", out)
        self.assertNotIn("Deleted", out)
        self.assertNotIn("Renamed", out)

    def test_ends_with_the_reminder_to_explain_why(self):
        (self.repo / "a.py").write_text("changed\n")
        git(self.repo, "add", "-A")
        self.assertIn("Tell the user", self.summary().stdout.strip().splitlines()[-1])

    def test_nothing_staged_exits_1(self):
        result = self.summary()
        self.assertEqual(result.returncode, 1)
        self.assertIn("nothing staged", result.stdout)

    def test_unstaged_changes_are_not_listed(self):
        (self.repo / "a.py").write_text("changed\n")
        (self.repo / "b.py").write_text("also\n")
        git(self.repo, "add", "a.py")
        out = self.summary().stdout
        self.assertIn("a.py", out)
        self.assertNotIn("b.py", out)


if __name__ == "__main__":
    unittest.main()
