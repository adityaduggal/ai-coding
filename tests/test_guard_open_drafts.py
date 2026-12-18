import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"
ASK = 1


class OpenDraftsGuardTest(unittest.TestCase):
    """`gh pr create` while the user has another open draft PR: the user chooses, never the agent."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(["git", "symbolic-ref", "HEAD", "refs/heads/feat/5-x"], cwd=self.repo, check=True)
        self.gh = base / "gh"

    def tearDown(self):
        self.tmp.cleanup()

    def guard(self, drafts_json):
        self.gh.write_text("#!/bin/sh\necho '%s'\n" % drafts_json)
        self.gh.chmod(0o755)
        env = dict(os.environ, PR_PREVIEW_GH=str(self.gh))
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--check",
                "gh pr create --draft --title x",
                "--cwd",
                str(self.repo),
            ],
            capture_output=True,
            text=True,
            env=env,
        )

    def test_open_draft_gives_the_choice_message(self):
        result = self.guard('[{"number": 9, "title": "t", "headRefName": "feat/4-o"}]')
        self.assertEqual(result.returncode, ASK)
        self.assertIn("gh-pr-create-draft-exists", result.stdout)

    def test_only_this_branchs_own_draft_does_not_count(self):
        result = self.guard('[{"number": 9, "title": "t", "headRefName": "feat/5-x"}]')
        self.assertEqual(result.returncode, ASK)
        self.assertNotIn("gh-pr-create-draft-exists", result.stdout)

    def test_no_draft_keeps_the_plain_question(self):
        result = self.guard("[]")
        self.assertEqual(result.returncode, ASK)
        self.assertNotIn("gh-pr-create-draft-exists", result.stdout)
