import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import envfixture  # noqa: E402
from envfixture import VALUES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"

SKIP_FORMS = (
    "git commit --no-verify -m x",
    "git commit -n -m x",
    "git commit -an -m x",
    "git -C . commit --no-verify -m x",
    "git push --no-verify",
    "git merge --no-verify feat/1-x",
    "SKIP=ruff git commit -m x",
    "PRE_COMMIT_ALLOW_NO_CONFIG=1 git commit -m x",
    "env SKIP=ruff git commit -m x",
    "A=1 SKIP=ruff,eslint git commit -m x",
    "bash -c 'SKIP=ruff git commit -m x'",
    "git -c core.hooksPath=/dev/null commit -m x",
    "git -C . -c core.hooksPath=/dev/null commit -m x",
    "git config core.hooksPath /dev/null",
    "git config --local core.hooksPath /tmp/hooks",
    "pre-commit uninstall",
)
ALLOWED = (
    "git commit -m x",
    "git commit -m 'text with --no-verify and -n inside'",
    "git commit -m 'x' --signoff",
    "git push",
    "git log -n 5",
    "git config --local --unset-all core.hooksPath",
    "git config core.hooksPath",
    "pre-commit install",
    "pre-commit run --all-files",
    "SITE=a git status",
    "git status",
)


class PreCommitGuardTest(unittest.TestCase):
    """The guard denies every way to skip pre-commit, and a commit without the hook."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bench, self.repo = envfixture.build(self.tmp.name)
        self.plain = Path(self.tmp.name) / "plain"
        self.plain.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.plain, check=True)
        subprocess.run(["git", "symbolic-ref", "HEAD", "refs/heads/feat/1-x"], cwd=self.plain, check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, command, cwd=None):
        env = {k: v for k, v in os.environ.items() if k not in VALUES and k != "BENCH_PATH"}
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--check", command, "--cwd", str(cwd or self.repo)],
            capture_output=True,
            text=True,
            env=env,
        )

    def test_every_skip_form_is_denied(self):
        for command in SKIP_FORMS:
            result = self.check(command)
            self.assertEqual(result.returncode, 2, "%s: %s" % (command, result.stdout))
            self.assertIn("pre-commit", result.stdout, command)

    def test_skip_forms_are_denied_in_ai_coding_and_in_a_plain_repo(self):
        for command in ("git commit --no-verify -m x", "SKIP=ruff git commit -m x"):
            self.assertEqual(self.check(command, ROOT).returncode, 2, command)
            self.assertEqual(self.check(command, self.plain).returncode, 2, command)

    def test_normal_commands_are_allowed(self):
        for command in ALLOWED:
            result = self.check(command)
            self.assertEqual(result.returncode, 0, "%s: %s" % (command, result.stdout))

    def test_commit_without_the_hook_is_denied_with_the_fix(self):
        (self.repo / ".git" / "hooks" / "pre-commit").unlink()
        for command in ("git commit -m x", "git -C . commit --amend -m x"):
            result = self.check(command)
            self.assertEqual(result.returncode, 2, "%s: %s" % (command, result.stdout))
            self.assertIn("pre-commit install", result.stdout)

    def test_other_commands_without_the_hook_are_allowed(self):
        (self.repo / ".git" / "hooks" / "pre-commit").unlink()
        for command in ("git status", "git log -n 3", "pre-commit install", "git add ."):
            self.assertEqual(self.check(command).returncode, 0, command)

    def test_a_repo_that_ai_coding_does_not_control_is_not_asked_for_the_hook(self):
        self.assertEqual(self.check("git commit -m x", self.plain).returncode, 0)


if __name__ == "__main__":
    unittest.main()
