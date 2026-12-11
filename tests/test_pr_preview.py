import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "pr-preview.py"
ISSUE = {"number": 5, "title": "Add the thing", "state": "OPEN", "body": "- [x] done\n- [ ] left one\n- [ ] left two"}


def git(cwd, *args):
	return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class PrPreviewTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		base = Path(self.tmp.name)
		self.repo = base / "repo"
		self.repo.mkdir()
		for args in (("init", "-q"), ("config", "user.email", "t@example.com"), ("config", "user.name", "t"), ("symbolic-ref", "HEAD", "refs/heads/master")):
			git(self.repo, *args)
		(self.repo / "ai-coding.json").write_text(json.dumps({"type": "tooling", "base_branch": "master", "protected_branches": ["master"]}))
		(self.repo / "keep.py").write_text("one\ntwo\n")
		git(self.repo, "add", ".")
		git(self.repo, "commit", "-q", "-m", "init")
		git(self.repo, "checkout", "-q", "-b", "feat/5-thing")
		self.gh = base / "gh"
		self.write_gh(ISSUE)

	def tearDown(self):
		self.tmp.cleanup()

	def write_gh(self, issue, code=0):
		data = Path(self.tmp.name) / "issue.json"
		data.write_text(json.dumps(issue))
		self.gh.write_text("#!/bin/sh\ncat '%s'\nexit %d\n" % (data, code))
		self.gh.chmod(0o755)

	def commit(self, name, text, message):
		(self.repo / name).parent.mkdir(parents=True, exist_ok=True)
		(self.repo / name).write_text(text)
		git(self.repo, "add", name)
		git(self.repo, "commit", "-q", "-m", message)

	def preview(self):
		env = dict(os.environ, PR_PREVIEW_GH=str(self.gh))
		return subprocess.run([sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True, env=env)

	def test_lists_commits_and_files_against_the_base(self):
		self.commit("new.py", "x\n", "feat: add new (#5)")
		(self.repo / "keep.py").write_text("one\ntwo\nthree\n")
		git(self.repo, "add", "keep.py")
		git(self.repo, "commit", "-q", "-m", "fix: keep (#5)")
		out = self.preview().stdout
		self.assertIn("Commits (2):", out)
		self.assertIn("feat: add new (#5)", out)
		self.assertIn("Added (1):", out)
		self.assertIn("new.py", out)
		self.assertIn("Changed (1):", out)
		self.assertIn("keep.py", out)

	def test_uncommitted_and_untracked_files_are_listed_as_not_in_the_pr(self):
		self.commit("new.py", "x\n", "feat: add new (#5)")
		(self.repo / "keep.py").write_text("edited\n")
		(self.repo / "notes.txt").write_text("n\n")
		out = self.preview().stdout
		self.assertIn("Not in the PR", out)
		self.assertIn("keep.py", out.split("Not in the PR")[1])
		self.assertIn("notes.txt", out.split("Not in the PR")[1])

	def test_shows_the_issue_and_its_open_tasks(self):
		self.commit("new.py", "x\n", "feat: add new (#5)")
		out = self.preview().stdout
		self.assertIn("Issue #5: Add the thing", out)
		self.assertIn("open tasks: 2", out)

	def test_says_whether_tests_and_docs_are_touched(self):
		self.commit("scripts/a.py", "x\n", "feat: a (#5)")
		out = self.preview().stdout
		self.assertIn("tests touched: no", out)
		self.assertIn("docs touched: no", out)
		self.commit("tests/test_a.py", "x\n", "test: a (#5)")
		self.commit("docs/a.md", "x\n", "docs: a (#5)")
		out = self.preview().stdout
		self.assertIn("tests touched: yes", out)
		self.assertIn("docs touched: yes", out)

	def test_says_when_the_branch_is_not_pushed(self):
		self.commit("new.py", "x\n", "feat: add new (#5)")
		self.assertIn("not pushed", self.preview().stdout)

	def test_ends_with_the_follow_up_question(self):
		self.commit("new.py", "x\n", "feat: add new (#5)")
		last = self.preview().stdout.strip().splitlines()[-1]
		self.assertIn("Ask the user", last)
		self.assertIn("anything else", last)
		self.assertIn("--draft", last)

	def test_no_commits_ahead_exits_1(self):
		result = self.preview()
		self.assertEqual(result.returncode, 1)
		self.assertIn("no commits", result.stdout)

	def test_gh_failure_still_prints_the_rest(self):
		self.commit("new.py", "x\n", "feat: add new (#5)")
		self.write_gh({}, code=1)
		result = self.preview()
		self.assertEqual(result.returncode, 0)
		self.assertIn("Commits (1):", result.stdout)
		self.assertIn("Issue #5", result.stdout)

	def test_branch_without_an_issue_number_says_so(self):
		git(self.repo, "checkout", "-q", "-b", "wip-stuff")
		self.commit("new.py", "x\n", "feat: add new")
		self.assertIn("no issue number", self.preview().stdout)


if __name__ == "__main__":
	unittest.main()
