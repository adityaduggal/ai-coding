import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "ship-branch.py"
FAKE_GH = """#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
open("LOG", "a").write(json.dumps(args) + "\\n")
if args[:2] == ["repo", "view"]:
	print("main")
elif args[:2] == ["pr", "list"]:
	print(open("PRS").read())
elif args[:2] == ["pr", "create"]:
	print("https://github.com/owner/demo/pull/5")
"""


def git(cwd, *args):
	return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class ShipBranchTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		base = Path(self.tmp.name)
		origin = base / "origin.git"
		git(base, "init", "-q", "--bare", str(origin))
		self.repo = base / "repo"
		self.repo.mkdir()
		git(self.repo, "init", "-q")
		git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
		git(self.repo, "config", "user.email", "t@example.com")
		git(self.repo, "config", "user.name", "t")
		git(self.repo, "remote", "add", "origin", str(origin))
		self.commit("a.txt", "chore: init")
		git(self.repo, "push", "-q", "origin", "main")
		self.log, self.prs = base / "log", base / "prs"
		self.prs.write_text("[]")
		self.gh = base / "gh"
		self.gh.write_text(FAKE_GH.replace("LOG", str(self.log)).replace("PRS", str(self.prs)))
		self.gh.chmod(0o755)

	def tearDown(self):
		self.tmp.cleanup()

	def commit(self, name, message):
		(self.repo / name).write_text(message)
		git(self.repo, "add", name)
		git(self.repo, "commit", "-q", "-m", message)

	def run_ship(self, **env):
		env = dict(os.environ, SHIP_BRANCH_GH=str(self.gh), **env)
		return subprocess.run([sys.executable, str(SCRIPT)], cwd=self.repo, capture_output=True, text=True, env=env)

	def gh_calls(self):
		return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

	def remote_branches(self):
		return git(self.repo, "ls-remote", "--heads", "origin")

	def test_first_commit_pushes_and_opens_a_draft_pr_with_issue_link(self):
		git(self.repo, "checkout", "-q", "-b", "feat/12-thing")
		self.commit("b.txt", "feat: add thing")
		result = self.run_ship()
		self.assertEqual(result.returncode, 0, result.stderr)
		self.assertIn("refs/heads/feat/12-thing", self.remote_branches())
		create = next(call for call in self.gh_calls() if call[:2] == ["pr", "create"])
		self.assertIn("--draft", create)
		self.assertEqual(create[create.index("--title") + 1], "feat: add thing")
		self.assertIn("Closes #12", create[create.index("--body") + 1])
		self.assertIn("gh pr ready 5 && gh pr merge 5 --squash", result.stdout)

	def test_body_uses_the_pr_template(self):
		template = self.repo / ".github" / "pull_request_template.md"
		template.parent.mkdir()
		template.write_text("## Linked issue\n\nCloses #\n\n## Doc impact\n\n- [ ] Docs\n")
		git(self.repo, "checkout", "-q", "-b", "feat/12-thing")
		self.commit("b.txt", "feat: add thing")
		self.run_ship()
		create = next(call for call in self.gh_calls() if call[:2] == ["pr", "create"])
		body = create[create.index("--body") + 1]
		self.assertIn("Closes #12\n", body)
		self.assertNotIn("Closes #\n", body)
		self.assertIn("- [ ] Docs", body)
		self.assertIn("- feat: add thing", body)

	def test_existing_pr_is_not_created_again(self):
		git(self.repo, "checkout", "-q", "-b", "fix/3-bug")
		self.commit("b.txt", "fix: bug")
		self.prs.write_text(json.dumps([{"number": 9, "state": "OPEN", "url": "https://github.com/owner/demo/pull/9"}]))
		result = self.run_ship()
		self.assertFalse([call for call in self.gh_calls() if call[:2] == ["pr", "create"]])
		self.assertIn("gh pr ready 9 && gh pr merge 9 --squash", result.stdout)

	def test_merged_pr_is_not_reopened(self):
		git(self.repo, "checkout", "-q", "-b", "fix/4-old")
		self.commit("b.txt", "fix: more")
		self.prs.write_text(json.dumps([{"number": 8, "state": "MERGED", "url": "u"}]))
		result = self.run_ship()
		self.assertFalse([call for call in self.gh_calls() if call[:2] == ["pr", "create"]])
		self.assertIn("#8 is merged", result.stdout)

	def test_long_lived_branch_is_skipped(self):
		self.commit("b.txt", "chore: on main")
		result = self.run_ship()
		self.assertEqual(result.returncode, 0)
		self.assertEqual(self.gh_calls(), [])

	def test_opt_out_variable_skips(self):
		git(self.repo, "checkout", "-q", "-b", "feat/1-x")
		self.commit("b.txt", "feat: x")
		self.run_ship(SHIP_BRANCH="0")
		self.assertNotIn("feat/1-x", self.remote_branches())

	def test_rebase_in_progress_is_skipped(self):
		git(self.repo, "checkout", "-q", "-b", "feat/2-x")
		self.commit("b.txt", "feat: x")
		(Path(git(self.repo, "rev-parse", "--absolute-git-dir")) / "rebase-merge").mkdir()
		self.run_ship()
		self.assertNotIn("feat/2-x", self.remote_branches())

	def test_push_failure_is_quiet_and_exits_zero(self):
		git(self.repo, "checkout", "-q", "-b", "feat/5-x")
		self.commit("b.txt", "feat: x")
		git(self.repo, "remote", "set-url", "origin", "/nonexistent/repo.git")
		result = self.run_ship()
		self.assertEqual(result.returncode, 0)
		self.assertIn("push failed", result.stdout + result.stderr)
		self.assertFalse([call for call in self.gh_calls() if call[:2] == ["pr", "create"]])
