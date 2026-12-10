import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "branch-check.py"
FAKE_GH = """#!/usr/bin/env python3
import sys
args = sys.argv[1:]
branch = args[args.index("--head") + 1]
path = "PRS_DIR/" + branch.replace("/", "_")
import os
print(open(path).read() if os.path.exists(path) else "[]")
"""


def git(cwd, *args):
	return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class BranchCheckTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		base = Path(self.tmp.name)
		self.repo = base / "repo"
		self.repo.mkdir()
		git(self.repo, "init", "-q")
		git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
		git(self.repo, "config", "user.email", "t@example.com")
		git(self.repo, "config", "user.name", "t")
		self.origin = base / "origin.git"
		git(base, "init", "-q", "--bare", str(self.origin))
		git(self.repo, "remote", "add", "origin", str(self.origin))
		(self.repo / "a.txt").write_text("a\n")
		git(self.repo, "add", "a.txt")
		git(self.repo, "commit", "-q", "-m", "init")
		self.prs = base / "prs"
		self.prs.mkdir()
		self.gh = base / "gh"
		self.gh.write_text(FAKE_GH.replace("PRS_DIR", str(self.prs)))
		self.gh.chmod(0o755)

	def tearDown(self):
		self.tmp.cleanup()

	def branch(self, name):
		git(self.repo, "branch", name)
		return git(self.repo, "rev-parse", name)

	def set_prs(self, name, prs):
		(self.prs / name.replace("/", "_")).write_text(json.dumps(prs))

	def run_check(self, *args, answer=""):
		env = dict(os.environ, WORKTREE_CHECK_GH=str(self.gh), GH_REPO="owner/demo")
		return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo, input=answer, capture_output=True, text=True, env=env)

	def test_no_other_branch_is_clean(self):
		result = self.run_check()
		self.assertEqual(result.returncode, 0, result.stdout)
		self.assertIn("no old branches", result.stdout)

	def test_merged_branch_gets_cleanup_commands(self):
		head = self.branch("feat/1-x")
		self.set_prs("feat/1-x", [{"number": 7, "state": "MERGED", "headRefOid": head}])
		result = self.run_check()
		self.assertEqual(result.returncode, 1)
		self.assertIn("git branch -D feat/1-x", result.stdout)
		self.assertIn("git pull", result.stdout)

	def test_open_pr_says_merge_it(self):
		head = self.branch("feat/2-y")
		self.set_prs("feat/2-y", [{"number": 8, "state": "OPEN", "headRefOid": head}])
		result = self.run_check()
		self.assertEqual(result.returncode, 1)
		self.assertIn("#8 is open", result.stdout)
		self.assertNotIn("git branch -D", result.stdout)

	def test_branch_without_pr_gets_push_command(self):
		self.branch("feat/3-z")
		result = self.run_check()
		self.assertEqual(result.returncode, 1)
		self.assertIn("no pull request", result.stdout)
		self.assertIn("git push -u origin feat/3-z", result.stdout)

	def test_closed_unmerged_pr_is_not_deleted(self):
		head = self.branch("feat/4-w")
		self.set_prs("feat/4-w", [{"number": 9, "state": "CLOSED", "headRefOid": head}])
		result = self.run_check()
		self.assertEqual(result.returncode, 1)
		self.assertIn("closed without a merge", result.stdout)
		self.assertNotIn("git branch -D", result.stdout)

	def test_commits_after_merge_are_not_deleted(self):
		self.branch("feat/5-v")
		self.set_prs("feat/5-v", [{"number": 10, "state": "MERGED", "headRefOid": "0" * 40}])
		result = self.run_check()
		self.assertEqual(result.returncode, 1)
		self.assertIn("after the merge", result.stdout)
		self.assertNotIn("git branch -D", result.stdout)

	def test_merged_branch_in_a_worktree_gets_worktree_commands(self):
		head = self.branch("feat/6-u")
		self.set_prs("feat/6-u", [{"number": 11, "state": "MERGED", "headRefOid": head}])
		wt = Path(self.tmp.name) / "wt"
		git(self.repo, "worktree", "add", "-q", str(wt), "feat/6-u")
		result = self.run_check()
		self.assertIn(f"python3 scripts/worktree-check.py {wt}", result.stdout)
		self.assertIn(f"git worktree remove {wt}", result.stdout)

	def test_remote_branch_gets_a_delete_command(self):
		head = self.branch("feat/7-r")
		git(self.repo, "push", "-q", "origin", "feat/7-r")
		self.set_prs("feat/7-r", [{"number": 12, "state": "MERGED", "headRefOid": head}])
		self.assertIn("git push origin --delete feat/7-r", self.run_check().stdout)

	def test_stale_remote_ref_gets_no_delete_command(self):
		head = self.branch("feat/8-s")
		git(self.repo, "update-ref", "refs/remotes/origin/feat/8-s", head)  # stale: the remote has no such branch
		self.set_prs("feat/8-s", [{"number": 13, "state": "MERGED", "headRefOid": head}])
		result = self.run_check()
		self.assertNotIn("--delete", result.stdout)
		self.assertIn("git fetch --prune", result.stdout)

	def merged(self, name, number):
		head = self.branch(name)
		self.set_prs(name, [{"number": number, "state": "MERGED", "headRefOid": head}])

	def branches(self):
		return git(self.repo, "branch", "--format=%(refname:short)").split()

	def test_clean_deletes_a_merged_branch(self):
		self.merged("feat/9-m", 14)
		result = self.run_check("--clean", "--yes")
		self.assertNotIn("feat/9-m", self.branches(), result.stdout)

	def test_clean_asks_first_and_no_keeps_the_branch(self):
		self.merged("feat/10-m", 15)
		self.run_check("--clean", answer="n\n")
		self.assertIn("feat/10-m", self.branches())

	def test_clean_never_touches_an_open_pr_branch(self):
		head = self.branch("feat/11-o")
		self.set_prs("feat/11-o", [{"number": 16, "state": "OPEN", "headRefOid": head}])
		result = self.run_check("--clean", "--yes")
		self.assertIn("feat/11-o", self.branches())
		self.assertEqual(result.returncode, 1)

	def test_clean_removes_the_worktree_and_its_branch(self):
		self.merged("feat/12-w", 17)
		wt = Path(self.tmp.name) / "wt12"
		git(self.repo, "worktree", "add", "-q", str(wt), "feat/12-w")
		self.run_check("--clean", "--yes")
		self.assertFalse(wt.exists())
		self.assertNotIn("feat/12-w", self.branches())

	def test_clean_keeps_a_dirty_worktree_and_its_branch(self):
		self.merged("feat/13-d", 18)
		wt = Path(self.tmp.name) / "wt13"
		git(self.repo, "worktree", "add", "-q", str(wt), "feat/13-d")
		(wt / "new.txt").write_text("unsaved\n")
		self.run_check("--clean", "--yes")
		self.assertTrue(wt.exists())
		self.assertIn("feat/13-d", self.branches())
