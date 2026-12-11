import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "sync-repos.py"
BASE = "version-13"


def git(cwd, *args):
	return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class SyncReposTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.base = Path(self.tmp.name)
		self.config = self.base / "repos.json"

	def tearDown(self):
		self.tmp.cleanup()

	def make(self, name, dependent=False):
		"""A clone of a bare remote, on BASE with one commit. Returns the clone path."""
		remote = self.base / (name + ".git")
		clone = self.base / name
		subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
		subprocess.run(["git", "clone", "-q", str(remote), str(clone)], check=True, capture_output=True)
		for args in (("config", "user.email", "t@example.com"), ("config", "user.name", "t"), ("checkout", "-q", "-b", BASE)):
			git(clone, *args)
		(clone / "a.txt").write_text("1\n")
		if dependent:
			(clone / "pkg").mkdir()
			(clone / "pkg" / "hooks.py").write_text("")
		git(clone, "add", ".")
		git(clone, "commit", "-q", "-m", "one")
		git(clone, "push", "-q", "origin", BASE)
		self.repos = getattr(self, "repos", [])
		self.repos.append({"name": name, "path": str(clone), "base": BASE, "dependent": dependent})
		self.config.write_text(json.dumps({"repos": self.repos}))
		return clone

	def push_upstream_commit(self, clone, name="two"):
		"""Another clone pushes a commit to the remote."""
		other = self.base / ("other-" + clone.name)
		subprocess.run(["git", "clone", "-q", str(self.base / (clone.name + ".git")), str(other)], check=True, capture_output=True)
		for args in (("config", "user.email", "t@example.com"), ("config", "user.name", "t"), ("checkout", "-q", BASE)):
			git(other, *args)
		(other / (name + ".txt")).write_text("x\n")
		git(other, "add", ".")
		git(other, "commit", "-q", "-m", name)
		git(other, "push", "-q", "origin", BASE)

	def run_sync(self, *args, stdin=None):
		env = dict(os.environ, SYNC_REPOS_CONFIG=str(self.config), GH_SSH_CMD="/nonexistent")
		return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env, input=stdin)

	def test_clean_repo_on_base_is_fast_forwarded(self):
		clone = self.make("ai-coding")
		self.push_upstream_commit(clone)
		result = self.run_sync()
		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
		self.assertIn("ai-coding: pulled 1 commit into %s" % BASE, result.stdout)
		self.assertTrue((clone / "two.txt").exists())

	def test_up_to_date_prints_nothing(self):
		self.make("ai-coding")
		result = self.run_sync()
		self.assertEqual((result.returncode, result.stdout), (0, ""))

	def test_repo_on_a_feature_branch_gets_its_base_updated_without_touching_the_work(self):
		clone = self.make("ai-coding")
		git(clone, "checkout", "-q", "-b", "feat/1-x")
		(clone / "wip.txt").write_text("uncommitted\n")
		self.push_upstream_commit(clone)
		result = self.run_sync()
		self.assertIn("updated local %s" % BASE, result.stdout)
		self.assertEqual(git(clone, "branch", "--show-current"), "feat/1-x")
		self.assertTrue((clone / "wip.txt").exists())
		self.assertEqual(git(clone, "rev-list", "--count", BASE), "2")

	def test_dirty_repo_on_base_is_not_pulled_and_is_reported(self):
		clone = self.make("ai-coding")
		(clone / "a.txt").write_text("edited\n")
		self.push_upstream_commit(clone)
		result = self.run_sync()
		self.assertEqual(result.returncode, 1)
		self.assertIn("not pulled", result.stdout)
		self.assertIn("uncommitted", result.stdout)
		self.assertEqual((clone / "a.txt").read_text(), "edited\n")

	def test_diverged_base_is_not_touched(self):
		clone = self.make("ai-coding")
		(clone / "local.txt").write_text("l\n")
		git(clone, "add", ".")
		git(clone, "commit", "-q", "-m", "local")
		self.push_upstream_commit(clone)
		result = self.run_sync()
		self.assertEqual(result.returncode, 1)
		self.assertIn("diverged", result.stdout)

	def test_missing_repo_is_skipped(self):
		self.make("ai-coding")
		self.repos.append({"name": "gone", "path": str(self.base / "gone"), "base": BASE})
		self.config.write_text(json.dumps({"repos": self.repos}))
		self.assertEqual(self.run_sync().stdout, "")

	def test_fetch_failure_is_reported(self):
		clone = self.make("ai-coding")
		git(clone, "remote", "set-url", "origin", str(self.base / "nope.git"))
		result = self.run_sync()
		self.assertEqual(result.returncode, 1)
		self.assertIn("ai-coding: cannot fetch", result.stdout)

	def test_check_changes_nothing(self):
		clone = self.make("ai-coding")
		self.push_upstream_commit(clone)
		result = self.run_sync("--check")
		self.assertIn("would pull 1 commit", result.stdout)
		self.assertFalse((clone / "two.txt").exists())

	def test_dependent_repo_reports_rule_drift_with_the_command(self):
		self.make("rigpl-erpnext", dependent=True)
		result = self.run_sync()
		self.assertIn("rigpl-erpnext: Claude settings differ from ai-coding", result.stdout)
		self.assertIn("sync-settings.py", result.stdout)

	def test_hook_prints_session_start_json_only_when_there_is_something(self):
		clone = self.make("ai-coding")
		self.assertEqual(self.run_sync("--hook", stdin="{}").stdout, "")
		self.push_upstream_commit(clone)
		out = json.loads(self.run_sync("--hook", stdin="{}").stdout)["hookSpecificOutput"]
		self.assertEqual(out["hookEventName"], "SessionStart")
		self.assertIn("pulled 1 commit", out["additionalContext"])

	def test_hook_fails_open_on_bad_input(self):
		result = self.run_sync("--hook", stdin="not json")
		self.assertEqual((result.returncode, result.stdout), (0, ""))


if __name__ == "__main__":
	unittest.main()
