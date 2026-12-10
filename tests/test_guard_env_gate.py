import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"
VALUES = {
	"SITE": "dev.local", "FRAPPE_MAJOR": "13", "PYTHON_VERSION": "3.8", "NODE_VERSION": "14.21",
	"GH_REPO": "owner/app", "GIT_REMOTE": "upstream", "BASE_BRANCH": "version-13",
}


def git(cwd, *args):
	subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class EnvGateTest(unittest.TestCase):
	"""Edits in a frappe-app are denied until check-env.py passes."""

	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		base = Path(self.tmp.name)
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

	def edit(self, path):
		env = {k: v for k, v in os.environ.items() if k not in VALUES and k != "BENCH_PATH"}
		return subprocess.run(
			[sys.executable, str(SCRIPT), "--check-edit", str(path), "--cwd", str(self.repo)],
			capture_output=True, text=True, env=env,
		)

	def test_no_env_file_denies_code_edits(self):
		result = self.edit(self.repo / "pkg" / "a.py")
		self.assertEqual(result.returncode, 2, result.stdout)
		self.assertIn("env-check", result.stdout)
		self.assertIn(".env", result.stdout)

	def test_failing_env_shows_the_failure_line(self):
		self.write_env(SITE="other.local")
		result = self.edit(self.repo / "pkg" / "a.py")
		self.assertEqual(result.returncode, 2, result.stdout)
		self.assertIn("SITE", result.stdout)

	def test_good_env_allows_edits(self):
		self.write_env()
		result = self.edit(self.repo / "pkg" / "a.py")
		self.assertEqual(result.returncode, 0, result.stdout)

	def test_env_files_stay_editable_so_the_user_can_fix_them(self):
		self.assertEqual(self.edit(self.repo / ".env").returncode, 0)
		self.assertEqual(self.edit(self.repo / ".env.example").returncode, 0)

	def test_paths_outside_the_repo_are_not_gated(self):
		self.assertEqual(self.edit(Path(self.tmp.name) / "notes.md").returncode, 0)

	def test_repo_without_hooks_py_is_not_gated(self):
		(self.repo / "pkg" / "hooks.py").unlink()
		self.assertEqual(self.edit(self.repo / "pkg" / "a.py").returncode, 0)


if __name__ == "__main__":
	unittest.main()
