import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import cleanup  # noqa: E402
import notify  # noqa: E402


class SweepTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.repo = self.dir / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/master")
        self.commit("start")
        self.tree = self.dir / "wt"
        self.git("worktree", "add", "-q", "-b", "feat/1-x", str(self.tree))
        self.head = self.git("rev-parse", "HEAD")
        gh = self.dir / "gh"
        prs = json.dumps([{"state": "MERGED", "headRefName": "feat/1-x", "headRefOid": self.head}])
        gh.write_text("#!/bin/sh\necho '%s'\n" % prs)
        gh.chmod(0o755)
        names = mock.patch.dict(os.environ, GH_REPO="o/r", WORKTREE_CHECK_GH=str(gh))
        names.start()
        self.addCleanup(names.stop)

    def git(self, *args, cwd=None):
        command = ["git", "-C", str(cwd or self.repo), *args]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, text, cwd=None):
        who = ["-c", "user.email=a@b", "-c", "user.name=a"]
        self.git(*who, "commit", "-q", "--allow-empty", "--no-verify", "-m", text, cwd=cwd)

    def sweep(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return cleanup.sweep(self.repo, cleanup.load_check())

    def test_a_merged_branch_and_its_worktree_go(self):
        self.assertIn("removed the merged branch feat/1-x", self.sweep()[0])
        self.assertFalse(self.tree.exists())
        self.assertNotIn("feat/1-x", self.git("branch", "--list"))

    def test_a_branch_with_a_later_commit_stays_without_a_word(self):
        self.commit("late", cwd=self.tree)
        self.assertEqual(self.sweep(), [])
        self.assertTrue(self.tree.is_dir())

    def test_a_locked_worktree_is_named(self):
        self.git("worktree", "lock", str(self.tree))
        self.assertIn("locked", self.sweep()[0])
        self.assertTrue(self.tree.is_dir())

    def test_the_long_lived_head_of_a_release_stays(self):
        self.git("branch", "version-15-hotfix")
        pr = {"headRefName": "version-15-hotfix", "headRefOid": self.head}
        cleanup.run(pr, self.repo, cleanup.load_check(), base=False)
        self.assertIn("version-15-hotfix", self.git("branch", "--list"))


class WaitsForOwnerTest(unittest.TestCase):
    def test_one_message_with_the_link(self):
        sent = []
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, HOME=home), mock.patch.object(
            notify, "credentials", lambda: ("t", "c")
        ), mock.patch.object(notify, "send", lambda text: sent.append(text) or True), mock.patch.object(
            notify, "FALLBACK", Path(home) / "fallback.json"
        ):
            notify.waits_for_owner("o/r", 7)
            notify.waits_for_owner("o/r", 7)
        self.assertEqual(len(sent), 1)
        self.assertIn("https://github.com/o/r/pull/7", sent[0])


if __name__ == "__main__":
    unittest.main()
