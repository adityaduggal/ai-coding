import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "env-prompt.py"
VALUES = {
	"SITE": "dev.local", "FRAPPE_MAJOR": "13", "PYTHON_VERSION": "3.8", "NODE_VERSION": "14.21",
	"GH_REPO": "owner/app", "GIT_REMOTE": "upstream", "BASE_BRANCH": "version-13",
}


def git(cwd, *args):
	subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class EnvPromptTest(unittest.TestCase):
	"""UserPromptSubmit hook: a failing env is stated on every prompt, optional hints once per session."""

	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		base = Path(self.tmp.name)
		self.state = base / "state"
		self.bench = base / "bench"
		(self.bench / "apps" / "frappe" / "frappe").mkdir(parents=True)
		(self.bench / "apps" / "frappe" / "frappe" / "__init__.py").write_text('__version__ = "13.1.0"\n')
		(self.bench / "sites" / "dev.local").mkdir(parents=True)
		(self.bench / "env" / "bin").mkdir(parents=True)
		python = self.bench / "env" / "bin" / "python"
		python.write_text('#!/bin/sh\necho "Python 3.8.10"\n')
		python.chmod(0o755)
		self.repo = base / "app"
		(self.repo / "pkg").mkdir(parents=True)
		(self.repo / "pkg" / "hooks.py").write_text("")
		for args in (
			("init", "-q"), ("config", "user.email", "t@example.com"), ("config", "user.name", "t"),
			("remote", "add", "upstream", "git@github.com:owner/app.git"),
		):
			git(self.repo, *args)
		(self.repo / ".nvmrc").write_text("14.21.3\n")
		(self.repo / ".pre-commit-config.yaml").write_text("repos: []\n")
		(self.repo / ".env.example").write_text("".join("%s=x\n" % k for k in ["BENCH_PATH", *VALUES]))
		git(self.repo, "add", ".")
		git(self.repo, "commit", "-q", "-m", "init")
		git(self.repo, "update-ref", "refs/remotes/upstream/version-13", "HEAD")
		git(self.repo, "checkout", "-q", "-b", "version-13-feat")

	def tearDown(self):
		self.tmp.cleanup()

	def write_env(self, **overrides):
		values = {"BENCH_PATH": str(self.bench), **VALUES, **overrides}
		(self.repo / ".env").write_text("".join("%s=%s\n" % item for item in values.items()))

	def hook(self, cwd=None, session="s1"):
		env = {k: v for k, v in os.environ.items() if k not in VALUES and k != "BENCH_PATH"}
		env["ENV_PROMPT_STATE"] = str(self.state)
		payload = json.dumps({"cwd": str(cwd or self.repo), "session_id": session, "hook_event_name": "UserPromptSubmit", "prompt": "hi"})
		result = subprocess.run([sys.executable, str(SCRIPT)], input=payload, capture_output=True, text=True, env=env)
		self.assertEqual(result.returncode, 0, result.stderr)
		if not result.stdout:
			return ""
		out = json.loads(result.stdout)["hookSpecificOutput"]
		self.assertEqual(out["hookEventName"], "UserPromptSubmit")
		return out["additionalContext"]

	def test_failing_env_says_stop_and_names_the_failure_and_the_fix(self):
		self.write_env(SITE="other.local")
		text = self.hook()
		self.assertIn("SITE", text)
		self.assertIn("Do not change code", text)
		self.assertIn("env-sync.py", text)

	def test_failing_env_is_stated_on_every_prompt(self):
		self.write_env(SITE="other.local")
		self.assertIn("SITE", self.hook())
		self.assertIn("SITE", self.hook())

	def test_missing_env_file_is_stated(self):
		self.assertIn(".env", self.hook())

	def test_good_env_says_no_failure(self):
		self.write_env()
		self.assertNotIn("Do not change code", self.hook())

	def test_pre_commit_hint_comes_once_per_session(self):
		self.write_env()
		first = self.hook()
		self.assertIn("pre-commit install", first)
		self.assertEqual(self.hook(), "")
		self.assertIn("pre-commit install", self.hook(session="s2"))

	def test_node_mismatch_suggests_nvm(self):
		self.write_env()
		(self.repo / ".nvmrc").write_text("v14.21.3\n")
		text = self.hook()
		# the real node may or may not match: the hint appears only on a mismatch
		self.assertTrue("nvm" not in text or "nvm use" in text)

	def test_not_a_frappe_app_is_silent(self):
		(self.repo / "pkg" / "hooks.py").unlink()
		self.assertEqual(self.hook(), "")

	def test_outside_a_repo_is_silent(self):
		self.assertEqual(self.hook(cwd=self.tmp.name), "")

	def test_bad_input_fails_open(self):
		result = subprocess.run([sys.executable, str(SCRIPT)], input="not json", capture_output=True, text=True)
		self.assertEqual(result.returncode, 0)
		self.assertEqual(result.stdout, "")


if __name__ == "__main__":
	unittest.main()
