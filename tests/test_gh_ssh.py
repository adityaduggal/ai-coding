import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import ghssh  # noqa: E402

SCRIPT = ROOT / "scripts" / "gh-ssh-check.py"
OK = "Hi someone! You've successfully authenticated, but GitHub does not provide shell access."
DENIED = "git@github.com: Permission denied (publickey)."


def git(cwd, *args):
	subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class GhSshTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.repo = Path(self.tmp.name) / "repo"
		self.repo.mkdir()
		git(self.repo, "init", "-q")
		git(self.repo, "remote", "add", "origin", "git@github.com:owner/app.git")
		self.ssh = Path(self.tmp.name) / "ssh"
		self._saved = os.environ.get("GH_SSH_CMD")
		os.environ["GH_SSH_CMD"] = str(self.ssh)

	def tearDown(self):
		if self._saved is None:
			os.environ.pop("GH_SSH_CMD", None)
		else:
			os.environ["GH_SSH_CMD"] = self._saved
		self.tmp.cleanup()

	def fake_ssh(self, output, code):
		out = Path(self.tmp.name) / "ssh.out"
		out.write_text(output + "\n")
		self.ssh.write_text("#!/bin/sh\ncat '%s' >&2\nexit %d\n" % (out, code))
		self.ssh.chmod(0o755)

	def test_authenticated_is_no_problem(self):
		self.fake_ssh(OK, 1)  # ssh -T github exits 1 even when it works
		self.assertIsNone(ghssh.problem(self.repo))

	def test_no_key_is_a_problem_that_names_the_reason(self):
		self.fake_ssh(DENIED, 255)
		self.assertIn("no SSH key", ghssh.problem(self.repo))

	def test_unreachable_port_22_is_a_problem(self):
		self.fake_ssh("ssh: connect to host github.com port 22: Connection timed out", 255)
		self.assertIn("port 22", ghssh.problem(self.repo))

	def test_unknown_host_key_is_a_problem(self):
		self.fake_ssh("Host key verification failed.", 255)
		self.assertIn("host key", ghssh.problem(self.repo))

	def test_missing_ssh_binary_is_a_problem(self):
		self.assertIn("ssh is not installed", ghssh.problem(self.repo))

	def test_https_only_repo_is_not_checked(self):
		git(self.repo, "remote", "set-url", "origin", "https://github.com/owner/app.git")
		self.fake_ssh(DENIED, 255)
		self.assertIsNone(ghssh.problem(self.repo))

	def test_guide_has_the_docs_link_and_the_steps(self):
		text = ghssh.guide()
		self.assertIn("https://docs.github.com/en/authentication/connecting-to-github-with-ssh", text)
		self.assertIn("gh auth login", text)
		self.assertIn("ssh -T git@github.com", text)
		self.assertIn("one step at a time", text)
		self.assertIn("!", text)

	def test_cli_prints_nothing_when_ok(self):
		self.fake_ssh(OK, 1)
		result = subprocess.run([sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True)
		self.assertEqual((result.returncode, result.stdout), (0, ""))

	def test_cli_prints_the_problem_and_exits_1(self):
		self.fake_ssh(DENIED, 255)
		result = subprocess.run([sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True)
		self.assertEqual(result.returncode, 1)
		self.assertIn("no SSH key", result.stdout)

	def test_cli_guide_prints_the_steps_with_the_problem(self):
		self.fake_ssh(DENIED, 255)
		result = subprocess.run([sys.executable, str(SCRIPT), str(self.repo), "--guide"], capture_output=True, text=True)
		self.assertIn("gh auth login", result.stdout)


if __name__ == "__main__":
	unittest.main()
