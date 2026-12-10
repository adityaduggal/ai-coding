import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check-env.py"
GOOD = {
	"SITE": "dev.local",
	"FRAPPE_MAJOR": "13",
	"PYTHON_VERSION": "3.8",
	"NODE_VERSION": "14.21",
	"GH_REPO": "owner/app",
	"GIT_REMOTE": "upstream",
	"BASE_BRANCH": "version-13",
}


def git(cwd, *args):
	subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class CheckEnvTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		base = Path(self.tmp.name)
		self.bench = base / "bench"
		self.repo = base / "repo"
		(self.bench / "apps" / "frappe" / "frappe").mkdir(parents=True)
		(self.bench / "apps" / "frappe" / "frappe" / "__init__.py").write_text('__version__ = "13.50.1"\n')
		(self.bench / "sites" / "dev.local").mkdir(parents=True)
		(self.bench / "env" / "bin").mkdir(parents=True)
		python = self.bench / "env" / "bin" / "python"
		python.write_text('#!/bin/sh\necho "Python 3.8.10"\n')
		python.chmod(0o755)
		self.repo.mkdir()
		git(self.repo, "init", "-q")
		git(self.repo, "config", "user.email", "t@example.com")
		git(self.repo, "config", "user.name", "t")
		git(self.repo, "remote", "add", "upstream", "git@github.com:owner/app.git")
		(self.repo / ".nvmrc").write_text("v14.21.3\n")
		(self.repo / "f").write_text("x")
		git(self.repo, "add", ".")
		git(self.repo, "commit", "-q", "-m", "init")
		git(self.repo, "update-ref", "refs/remotes/upstream/version-13", "HEAD")
		git(self.repo, "checkout", "-q", "-b", "feat/x")
		self.example = "\n".join(["BENCH_PATH=x"] + [f"{k}=x" for k in GOOD]) + "\n"
		(self.repo / ".env.example").write_text(self.example)
		self.write_env({})

	def tearDown(self):
		self.tmp.cleanup()

	def write_env(self, overrides):
		values = {"BENCH_PATH": str(self.bench), **GOOD, **overrides}
		(self.repo / ".env").write_text("".join(f"{k}={v}\n" for k, v in values.items()))

	def run_check(self):
		env = {k: v for k, v in os.environ.items() if k not in GOOD and k != "BENCH_PATH"}
		return subprocess.run([sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True, env=env)

	def assert_one_failure(self, word):
		result = self.run_check()
		self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
		lines = result.stdout.strip().splitlines()
		self.assertEqual(len(lines), 1, lines)
		self.assertIn(word, lines[0])

	def test_good_env_prints_nothing(self):
		result = self.run_check()
		self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

	def test_missing_env_file_names_the_template(self):
		(self.repo / ".env").unlink()
		self.assert_one_failure(".env.example")

	def test_variable_missing_from_env(self):
		(self.repo / ".env").write_text((self.repo / ".env").read_text().replace("GIT_REMOTE=upstream\n", ""))
		self.assert_one_failure("GIT_REMOTE")

	def test_empty_variable(self):
		self.write_env({"NODE_VERSION": ""})
		self.assert_one_failure("NODE_VERSION")

	def test_wrong_bench_path(self):
		self.write_env({"BENCH_PATH": str(self.bench / "nope")})
		self.assert_one_failure("BENCH_PATH")

	def test_wrong_site(self):
		self.write_env({"SITE": "other.local"})
		self.assert_one_failure("SITE")

	def test_wrong_frappe_major(self):
		self.write_env({"FRAPPE_MAJOR": "14", "BASE_BRANCH": "version-13"})
		self.assert_one_failure("FRAPPE_MAJOR")

	def test_wrong_python_version(self):
		self.write_env({"PYTHON_VERSION": "3.10"})
		self.assert_one_failure("PYTHON_VERSION")

	def test_wrong_node_version(self):
		self.write_env({"NODE_VERSION": "16.0"})
		self.assert_one_failure("NODE_VERSION")

	def test_missing_nvmrc(self):
		(self.repo / ".nvmrc").unlink()
		self.assert_one_failure(".nvmrc")

	def test_wrong_base_branch_not_in_remote(self):
		self.write_env({"BASE_BRANCH": "version-99"})
		self.assert_one_failure("BASE_BRANCH")

	def test_base_branch_not_an_ancestor_of_the_work_branch(self):
		git(self.repo, "checkout", "-q", "--orphan", "other")
		git(self.repo, "commit", "-q", "--allow-empty", "-m", "unrelated")
		self.assert_one_failure("BASE_BRANCH")

	def test_missing_example_file_is_one_clear_failure(self):
		(self.repo / ".env.example").unlink()
		self.assert_one_failure("env-sync.py")

	def test_required_variables_do_not_depend_on_the_example(self):
		(self.repo / ".env.example").write_text("SITE=x\n")
		(self.repo / ".env").write_text("SITE=dev.local\n")
		result = self.run_check()
		self.assertEqual(result.returncode, 1)
		self.assertIn("BENCH_PATH", result.stdout)

	def test_wrong_gh_repo(self):
		self.write_env({"GH_REPO": "someone/else"})
		self.assert_one_failure("GH_REPO")

	def test_wrong_git_remote(self):
		self.write_env({"GIT_REMOTE": "origin"})
		result = self.run_check()
		self.assertEqual(result.returncode, 1)
		self.assertIn("GIT_REMOTE", result.stdout)


if __name__ == "__main__":
	unittest.main()
