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
KEY = "/home/u/.ssh/id_work"
OFFERED = "debug1: Offering public key: %s ED25519 SHA256:abc explicit" % KEY
ACCEPTED = "debug1: Server accepts key: %s ED25519 SHA256:abc explicit" % KEY
LOCKED = "\n".join([OFFERED, ACCEPTED, DENIED])
NOT_ON_ACCOUNT = "\n".join([OFFERED, DENIED])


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

    def test_ssh_command_follows_core_sshcommand_unless_env_is_set(self):
        git(self.repo, "config", "core.sshCommand", "my-ssh -q")
        self.assertEqual(ghssh.ssh_command(self.repo), [str(self.ssh)])
        del os.environ["GH_SSH_CMD"]
        self.assertEqual(ghssh.ssh_command(self.repo), ["my-ssh", "-q"])

    def test_authenticated_is_no_problem(self):
        self.fake_ssh(OK, 1)  # ssh -T github exits 1 even when it works
        self.assertIsNone(ghssh.problem(self.repo))

    def test_no_key_is_a_problem_that_names_the_reason(self):
        self.fake_ssh(DENIED, 255)
        self.assertIn("no SSH key", ghssh.problem(self.repo))

    def test_key_that_github_accepts_but_cannot_sign_is_locked(self):
        self.fake_ssh(LOCKED, 255)
        kind, message = ghssh.diagnose(self.repo)
        self.assertEqual(kind, "locked")
        self.assertIn("passphrase", message)
        self.assertIn("ssh-agent", message)
        self.assertIn(KEY, message)

    def test_key_that_github_does_not_accept_is_not_on_the_account(self):
        self.fake_ssh(NOT_ON_ACCOUNT, 255)
        kind, message = ghssh.diagnose(self.repo)
        self.assertEqual(kind, "not-on-account")
        self.assertIn("not on your account", message)

    def test_nothing_offered_is_no_key(self):
        self.fake_ssh(DENIED, 255)
        self.assertEqual(ghssh.diagnose(self.repo)[0], "no-key")

    def test_diagnose_is_none_when_it_works(self):
        self.fake_ssh(OK, 1)
        self.assertIsNone(ghssh.diagnose(self.repo))

    def test_the_cli_guide_names_the_exact_key_path_without_punctuation(self):
        self.fake_ssh(LOCKED, 255)
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo), "--guide"], capture_output=True, text=True
        )
        self.assertIn("ssh-add %s" % KEY, result.stdout)

    def test_key_of_strips_trailing_punctuation(self):
        self.assertEqual(ghssh.key_of("GitHub accepts the key /a/b, but x"), "/a/b")
        self.assertEqual(ghssh.key_of("GitHub refused the key /a/b: it is"), "/a/b")
        self.assertEqual(ghssh.key_of("no key here"), "")

    def test_locked_guide_says_ssh_add_in_a_real_terminal_not_with_a_bang(self):
        os.environ["SSH_AUTH_SOCK"] = "/tmp/ssh-x/agent.1"
        text = ghssh.guide("locked", KEY)
        self.assertIn("SSH_AUTH_SOCK=/tmp/ssh-x/agent.1 ssh-add %s" % KEY, text)
        self.assertIn("separate terminal", text)
        self.assertIn("no terminal", text)
        self.assertNotIn("`! ssh-add", text)
        self.assertNotIn("Generate a new SSH key", text)
        self.assertIn("one step at a time", text)

    def test_locked_guide_without_an_agent_socket_says_to_start_one(self):
        os.environ.pop("SSH_AUTH_SOCK", None)
        self.assertIn("ssh-agent", ghssh.guide("locked", KEY))

    def test_guides_run_the_check_from_this_checkout(self):
        for kind in ("locked", "not-on-account", "no-key"):
            self.assertIn(str(ghssh.ROOT / "scripts" / "gh-ssh-check.py"), ghssh.guide(kind, KEY))

    def test_not_on_account_guide_uploads_the_public_key(self):
        text = ghssh.guide("not-on-account", KEY)
        self.assertIn("gh auth refresh -h github.com -s admin:public_key", text)
        self.assertIn("gh ssh-key add %s.pub" % KEY, text)

    def test_no_key_guide_is_the_first_time_setup(self):
        self.assertIn("gh auth login", ghssh.guide("no-key"))
        self.assertIn("gh auth login", ghssh.guide())

    def test_cli_guide_for_a_locked_key_says_ssh_add(self):
        self.fake_ssh(LOCKED, 255)
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo), "--guide"], capture_output=True, text=True
        )
        self.assertIn("ssh-add", result.stdout)
        self.assertNotIn("Generate a new SSH key", result.stdout)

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
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo), "--guide"], capture_output=True, text=True
        )
        self.assertIn("gh auth login", result.stdout)


if __name__ == "__main__":
    unittest.main()
