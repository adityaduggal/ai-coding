import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "issue-status.py"
FAKE_GH = """#!/bin/sh
if [ "$3" = "404" ]; then exit 1; fi
cat <<'JSON'
{"title":"Do it","state":"OPEN","body":"- [x] a\\n- [ ] b\\n- [ ] c"}
JSON
"""


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class IssueStatusTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        for args in (
            ("init", "-q"),
            ("symbolic-ref", "HEAD", "refs/heads/main"),
            ("config", "user.email", "t@e.c"),
            ("config", "user.name", "t"),
        ):
            git(self.repo, *args)
        self.gh = Path(self.tmp.name) / "gh"
        self.gh.write_text(FAKE_GH)
        self.gh.chmod(0o755)
        self.commit("feat: first (#5)")

    def tearDown(self):
        self.tmp.cleanup()

    def commit(self, message):
        git(self.repo, "commit", "-q", "--allow-empty", "-m", message)

    def run_script(self, *args):
        env = dict(os.environ, ISSUE_STATUS_GH=str(self.gh))
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=self.repo, capture_output=True, text=True, env=env
        )

    def test_issue_without_commits_may_start(self):
        result = self.run_script("7")
        self.assertEqual(result.returncode, 0)
        self.assertIn("open tasks: 2", result.stdout)
        self.assertIn("Start the issue", result.stdout)

    def test_commit_subject_naming_the_issue_is_found(self):
        result = self.run_script("5")
        self.assertEqual(result.returncode, 1)
        self.assertIn("feat: first (#5)", result.stdout)

    def test_squash_body_naming_the_issue_is_found(self):
        self.commit("feat: big (#9)\n\n* fix: part (#7)\n* feat: part (#8)")
        self.assertEqual(self.run_script("7").returncode, 1)

    def test_longer_number_is_not_a_match(self):
        self.commit("feat: other (#57)")
        self.assertEqual(self.run_script("7").returncode, 0)

    def test_unreadable_issue_fails(self):
        self.assertEqual(self.run_script("404").returncode, 2)

    def test_bad_input_prints_usage(self):
        self.assertEqual(self.run_script("x").returncode, 2)


if __name__ == "__main__":
    unittest.main()
