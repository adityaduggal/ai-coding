import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("guard", SCRIPT)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def git(cwd, *args):
	subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def run(*args, stdin=None, cwd=None):
	env = dict(os.environ)
	env.pop("FRAPPE_MAJOR", None)
	return subprocess.run([sys.executable, str(SCRIPT), *args], input=stdin, capture_output=True, text=True, cwd=cwd, env=env)


class SegmentsTest(unittest.TestCase):
	def test_splits_on_operators_and_newlines(self):
		segs = guard.segments("cd /x && git status; echo a | head\nls")
		self.assertEqual([s[0] for s in segs], ["cd", "git", "echo", "head", "ls"])

	def test_quoted_text_stays_one_token(self):
		segs = guard.segments('gh issue create --body "run bench migrate; then rm -rf /"')
		self.assertEqual(len(segs), 1)

	def test_drops_prefixes_and_env(self):
		self.assertEqual(guard.segments("FOO=1 sudo rtk bypass bench migrate")[0][:2], ["bench", "migrate"])

	def test_checks_inside_bash_c(self):
		self.assertEqual(guard.segments("bash -c 'bench migrate'")[0][:2], ["bench", "migrate"])

	def test_skips_heredoc_body(self):
		segs = guard.segments("cat > f.md <<'EOF'\nbench migrate\nEOF\nls")
		self.assertEqual([s[0] for s in segs], ["cat", "ls"])


class RepoTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.plain = Path(self.tmp.name) / "plain"
		self.app = Path(self.tmp.name) / "app"
		for repo, branch in ((self.plain, "feat/x"), (self.app, "version-13")):
			repo.mkdir()
			git(repo, "init", "-q")
			git(repo, "symbolic-ref", "HEAD", f"refs/heads/{branch}")
		(self.app / "pkg").mkdir()
		(self.app / "pkg" / "hooks.py").write_text("")

	def tearDown(self):
		self.tmp.cleanup()

	def test_bench_denied_only_in_frappe_app(self):
		self.assertEqual(run("--check", "bench --site s migrate", "--cwd", str(self.app)).returncode, 2)
		self.assertEqual(run("--check", "bench --site s migrate", "--cwd", str(self.plain)).returncode, 0)

	def test_branch_condition(self):
		self.assertEqual(run("--check", "git push", "--cwd", str(self.app)).returncode, 2)
		self.assertEqual(run("--check", "git push", "--cwd", str(self.plain)).returncode, 0)

	def test_ask_rule(self):
		self.assertEqual(run("--check", "gh pr merge 5", "--cwd", str(self.plain)).returncode, 1)

	def test_deny_beats_ask(self):
		result = run("--check", "gh pr merge 5 && git push --force", "--cwd", str(self.plain))
		self.assertEqual(result.returncode, 2)
		self.assertIn("git-force-push", result.stdout)

	def test_rm_inside_temp_is_allowed(self):
		target = Path(tempfile.gettempdir()) / "guard-test-dir"
		self.assertEqual(run("--check", f"rm -rf {target}", "--cwd", str(self.plain)).returncode, 0)
		self.assertEqual(run("--check", "rm -rf /home/nobody/build", "--cwd", str(self.plain)).returncode, 2)

	def test_worktree_remove_runs_the_check(self):
		result = run("--check", f"git worktree remove {self.plain}", "--cwd", str(self.plain))
		self.assertEqual(result.returncode, 2)
		self.assertIn("worktree-remove-unmerged", result.stdout)

	def test_pii_in_issue_body_and_body_file(self):
		pan = "".join(["Z", "Z", "Z", "P", "Z", "9", "9", "9", "9", "Z"])
		self.assertEqual(run("--check", f"gh issue create --title t --body 'pan {pan}'", "--cwd", str(self.plain)).returncode, 2)
		body = self.plain / "body.md"
		body.write_text(f"pan {pan}\n")
		self.assertEqual(run("--check", "gh pr comment 5 --body-file body.md", "--cwd", str(self.plain)).returncode, 2)
		self.assertEqual(run("--check", "gh issue create --title t --body clean", "--cwd", str(self.plain)).returncode, 0)

	def test_edit_of_core_denied_in_frappe_app(self):
		self.assertEqual(run("--check-edit", "/b/apps/frappe/frappe/x.py", "--cwd", str(self.app)).returncode, 2)
		self.assertEqual(run("--check-edit", "/b/apps/frappe/frappe/x.py", "--cwd", str(self.plain)).returncode, 0)

	def test_hook_output_format(self):
		payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push -f"}, "cwd": str(self.plain)})
		out = json.loads(run(stdin=payload).stdout)["hookSpecificOutput"]
		self.assertEqual(out["permissionDecision"], "deny")
		self.assertEqual(out["hookEventName"], "PreToolUse")

	def test_hook_allow_prints_nothing(self):
		payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": str(self.plain)})
		result = run(stdin=payload)
		self.assertEqual((result.returncode, result.stdout), (0, ""))

	def test_hook_fails_open(self):
		result = run(stdin="not json")
		self.assertEqual(result.returncode, 0)
		self.assertIn("action allowed", result.stderr)


class InlineRuleTests(unittest.TestCase):
	def test_every_rule_passes_its_tests(self):
		result = run("--test")
		self.assertEqual(result.returncode, 0, result.stdout)


class BranchStopTest(unittest.TestCase):
	"""The hard stop: no new branch while branch-check.py finds an old one."""

	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		base = Path(self.tmp.name)
		self.repo = base / "repo"
		self.repo.mkdir()
		for args in (("init", "-q"), ("symbolic-ref", "HEAD", "refs/heads/main"), ("config", "user.email", "t@example.com"), ("config", "user.name", "t")):
			git(self.repo, *args)
		(self.repo / "a.txt").write_text("a\n")
		git(self.repo, "add", "a.txt")
		git(self.repo, "commit", "-q", "-m", "init")
		self.gh = base / "gh"
		self.gh.write_text("#!/bin/sh\necho '[]'\n")
		self.gh.chmod(0o755)
		self.env = unittest.mock.patch.dict(os.environ, {"WORKTREE_CHECK_GH": str(self.gh), "GH_REPO": "owner/demo"})
		self.env.start()

	def tearDown(self):
		self.env.stop()
		self.tmp.cleanup()

	def check(self, command):
		return run("--check", command, "--cwd", str(self.repo))

	def test_new_branch_is_allowed_when_no_old_branch_exists(self):
		self.assertEqual(self.check("git checkout -b feat/2-x").returncode, 0)

	def test_new_branch_is_denied_while_an_old_branch_has_no_pr(self):
		git(self.repo, "branch", "feat/1-old")
		for command in ("git checkout -b feat/2-x", "git switch -c feat/2-x", f"git worktree add {self.repo}/../w"):
			result = self.check(command)
			self.assertEqual(result.returncode, 2, command)
			self.assertIn("old-branches-unfinished", result.stdout)

	def test_other_git_commands_are_allowed_while_an_old_branch_exists(self):
		git(self.repo, "branch", "feat/1-old")
		self.assertEqual(self.check("git checkout feat/1-old").returncode, 0)
		self.assertEqual(self.check("git status").returncode, 0)

	def test_clean_is_user_only(self):
		result = self.check("python3 scripts/branch-check.py --clean --yes")
		self.assertEqual(result.returncode, 2)
		self.assertIn("branch-clean-user-only", result.stdout)


if __name__ == "__main__":
	unittest.main()
