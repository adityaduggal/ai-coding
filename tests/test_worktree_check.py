import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "worktree-check.py"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class WorktreeCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "remote", "add", "origin", "git@github.com:owner/demo.git")
        (self.repo / "a.txt").write_text("a\n")
        git(self.repo, "add", "a.txt")
        git(self.repo, "commit", "-q", "-m", "init")
        self.wt = base / "wt"
        git(self.repo, "worktree", "add", "-q", "-b", "feat/1-x", str(self.wt))
        (self.wt / "b.txt").write_text("b\n")
        git(self.wt, "add", "b.txt")
        git(self.wt, "commit", "-q", "-m", "feat")
        self.head = git(self.wt, "rev-parse", "HEAD")
        self.fake_gh = base / "gh"
        self.pr_file = base / "prs.json"

    def tearDown(self):
        self.tmp.cleanup()

    def set_prs(self, prs):
        self.pr_file.write_text(json.dumps(prs))
        self.fake_gh.write_text(f"#!/bin/sh\ncat {self.pr_file}\n")
        self.fake_gh.chmod(0o755)

    def run_check(self):
        env = dict(os.environ, WORKTREE_CHECK_GH=str(self.fake_gh))
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.wt)], capture_output=True, text=True, env=env
        )

    def test_merged_pr_at_head_is_safe(self):
        self.set_prs([{"number": 7, "state": "MERGED", "headRefOid": self.head}])
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("safe to remove", result.stdout)

    def test_no_pr_is_not_safe(self):
        self.set_prs([])
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("no pull request", result.stdout)

    def test_open_pr_is_not_safe(self):
        self.set_prs([{"number": 7, "state": "OPEN", "headRefOid": self.head}])
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("not merged", result.stdout)

    def test_closed_unmerged_pr_is_not_safe(self):
        self.set_prs([{"number": 7, "state": "CLOSED", "headRefOid": self.head}])
        self.assertEqual(self.run_check().returncode, 1)

    def test_commit_after_merge_is_not_safe(self):
        self.set_prs([{"number": 7, "state": "MERGED", "headRefOid": "0" * 40}])
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("not in the merged pull request", result.stdout)

    def test_uncommitted_change_is_not_safe(self):
        self.set_prs([{"number": 7, "state": "MERGED", "headRefOid": self.head}])
        (self.wt / "c.txt").write_text("c\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("uncommitted", result.stdout)

    def test_locked_worktree_is_not_safe(self):
        self.set_prs([{"number": 7, "state": "MERGED", "headRefOid": self.head}])
        git(
            self.repo,
            "worktree",
            "lock",
            "--reason",
            "claude session feat/1-x (pid 4242 start 1)",
            str(self.wt),
        )
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("locked", result.stdout)
        self.assertIn("pid 4242", result.stdout)
        self.assertIn("git worktree unlock", result.stdout)

    def test_unlocked_worktree_has_no_lock_problem(self):
        self.set_prs([{"number": 7, "state": "MERGED", "headRefOid": self.head}])
        git(self.repo, "worktree", "lock", str(self.wt))
        git(self.repo, "worktree", "unlock", str(self.wt))
        self.assertEqual(self.run_check().returncode, 0)

    def test_checks_every_github_remote(self):
        git(self.repo, "remote", "add", "upstream", "https://github.com/owner/fork.git")
        self.fake_gh.write_text(
            "#!/bin/sh\n"
            'case "$*" in *owner/fork*) echo \'[{"number": 9, "state": "MERGED", "headRefOid": "'
            + self.head
            + "\"}]' ;; *) echo '[]' ;; esac\n"
        )
        self.fake_gh.chmod(0o755)
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_main_checkout_is_not_a_worktree(self):
        self.set_prs([{"number": 7, "state": "MERGED", "headRefOid": self.head}])
        env = dict(os.environ, WORKTREE_CHECK_GH=str(self.fake_gh))
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True, env=env
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("main checkout", result.stdout)


if __name__ == "__main__":
    unittest.main()
