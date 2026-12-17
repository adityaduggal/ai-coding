import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "finish-commands.py"


def git(cwd, *args):
	return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class FinishCommandsTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		base = Path(self.tmp.name).resolve()
		self.remote = base / "remote.git"
		git(base, "init", "-q", "--bare", str(self.remote))
		self.repo = base / "repo"
		self.repo.mkdir()
		git(self.repo, "init", "-q")
		git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
		git(self.repo, "config", "user.email", "t@example.com")
		git(self.repo, "config", "user.name", "t")
		git(self.repo, "remote", "add", "origin", str(self.remote))
		git(self.repo, "remote", "add", "gh", "git@github.com:owner/demo.git")
		(self.repo / "a.txt").write_text("a\n")
		git(self.repo, "add", "a.txt")
		git(self.repo, "commit", "-q", "-m", "init")
		self.wt = base / "wt"
		git(self.repo, "worktree", "add", "-q", "-b", "feat/1-x", str(self.wt))
		self.fake_gh = base / "gh"
		self.set_prs([{"number": 7, "state": "OPEN", "headRefOid": "0" * 40}])

	def tearDown(self):
		self.tmp.cleanup()

	def set_prs(self, prs):
		self.prs = prs
		self.set_gh()

	def set_gh(self, poi=False, delete_on_merge=None):
		"""A fake gh. delete_on_merge None: `gh repo view` fails."""
		base = Path(self.tmp.name)
		(base / "prs.json").write_text(json.dumps(self.prs))
		(base / "ext").write_text("gh poi\tseachicken/gh-poi\tv0.18.0\n" if poi else "")
		view = "exit 1" if delete_on_merge is None else "echo '%s'" % json.dumps({"deleteBranchOnMerge": delete_on_merge})
		self.fake_gh.write_text('#!/bin/sh\ncase "$1" in\nextension) cat %s ;;\nrepo) %s ;;\n*) cat %s ;;\nesac\n' % (base / "ext", view, base / "prs.json"))
		self.fake_gh.chmod(0o755)

	def run_script(self, branch="feat/1-x"):
		env = dict(os.environ, WORKTREE_CHECK_GH=str(self.fake_gh))
		return subprocess.run([sys.executable, str(SCRIPT), branch], cwd=self.wt, capture_output=True, text=True, env=env)

	def commands(self, out):
		return [line for line in out.splitlines() if line and not line.startswith("#")]

	def test_prints_the_commands_in_order(self):
		git(self.wt, "push", "-q", "origin", "feat/1-x")
		result = self.run_script()
		self.assertEqual(result.returncode, 0, result.stderr)
		lines = [l.split("   #")[0] for l in self.commands(result.stdout)]
		self.assertEqual(
			lines,
			[
				"cd %s" % self.repo,
				"gh pr ready 7 && gh pr merge 7 --squash --auto",
				"git worktree remove %s" % self.wt,
				"git branch -D feat/1-x",
				"git push origin --delete feat/1-x",
				"git fetch --prune && git pull",
			],
		)
		self.assertIn("worktree-check", result.stdout)

	def test_with_gh_poi_prints_only_merge_poi_and_pull(self):
		git(self.wt, "push", "-q", "origin", "feat/1-x")
		self.set_gh(poi=True, delete_on_merge=True)
		out = self.run_script().stdout
		self.assertEqual(
			self.commands(out),
			["cd %s" % self.repo, "gh pr ready 7 && gh pr merge 7 --squash --auto", "gh poi", "git fetch --prune && git pull"],
		)

	def test_the_next_commands_wait_for_the_merge_and_the_session(self):
		for poi in (True, False):
			self.set_gh(poi=poi)
			out = self.run_script().stdout
			wait = out.index("shows the PR merged")
			self.assertLess(out.index("--squash --auto"), wait)
			self.assertLess(wait, out.index("gh poi" if poi else "git worktree remove"))
			self.assertIn("session that owns the worktree has ended", out)

	def test_with_gh_poi_the_lock_notice_stays(self):
		self.set_gh(poi=True)
		git(self.repo, "worktree", "lock", "--reason", "claude session feat/1-x (pid 4242 start 1)", str(self.wt))
		self.assertIn("git worktree unlock %s" % self.wt, self.run_script().stdout)

	def test_remote_delete_only_when_github_keeps_the_branch(self):
		git(self.wt, "push", "-q", "origin", "feat/1-x")
		for poi in (True, False):
			for setting, printed in ((True, False), (False, True), (None, True)):
				self.set_gh(poi=poi, delete_on_merge=setting)
				out = self.run_script().stdout
				self.assertEqual("git push origin --delete feat/1-x" in out, printed, (poi, setting))

	def test_a_repo_with_only_upstream_gets_upstream_commands(self):
		git(self.repo, "remote", "rename", "origin", "upstream")
		git(self.wt, "push", "-q", "upstream", "feat/1-x")
		out = self.run_script().stdout
		self.assertIn("git push upstream --delete feat/1-x", out)
		self.assertNotIn("origin", out)

	def test_synced_settings_are_dropped_before_the_worktree_is_removed(self):
		(self.wt / "hooks.py").write_text("")
		git(self.wt, "add", "hooks.py")
		git(self.wt, "commit", "-q", "-m", "app")
		subprocess.run([sys.executable, str(SCRIPT.parent / "sync-settings.py"), str(self.wt)], check=True, capture_output=True)
		out = self.run_script().stdout
		self.assertLess(out.index("rm %s/.claude/settings.json" % self.wt), out.index("git worktree remove"))
		self.assertNotIn("uncommitted", out)
		self.set_gh(poi=True)
		out = self.run_script().stdout
		self.assertLess(out.index("rm %s/.claude/settings.json" % self.wt), out.index("\ngh poi\n"))

	def test_no_delete_command_when_remote_branch_is_gone(self):
		result = self.run_script()
		self.assertNotIn("--delete", result.stdout)

	def test_locked_worktree_prints_pid_and_unlock(self):
		git(self.repo, "worktree", "lock", "--reason", "claude session feat/1-x (pid 4242 start 1)", str(self.wt))
		result = self.run_script()
		self.assertIn("pid 4242", result.stdout)
		self.assertIn("git worktree unlock %s" % self.wt, result.stdout)

	def test_no_open_pr_prints_no_merge_command(self):
		self.set_prs([])
		result = self.run_script()
		self.assertNotIn("gh pr merge", result.stdout)
		self.assertIn("No open pull request", result.stdout)

	def test_branch_without_worktree_skips_remove(self):
		git(self.repo, "branch", "feat/2-y")
		result = self.run_script("feat/2-y")
		self.assertEqual(result.returncode, 0, result.stderr)
		self.assertNotIn("worktree remove", result.stdout)

	def test_unknown_branch_fails(self):
		self.assertEqual(self.run_script("nope").returncode, 1)

	def test_it_runs_nothing_that_changes_the_repo(self):
		before = git(self.repo, "branch", "--list")
		self.run_script()
		self.assertEqual(git(self.repo, "branch", "--list"), before)
		self.assertTrue(self.wt.exists())


if __name__ == "__main__":
	unittest.main()
