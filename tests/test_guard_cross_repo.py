import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import envfixture  # noqa: E402
from envfixture import VALUES, git  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"
ALLOW, ASK, DENY = 0, 1, 2


class CrossRepoTest(unittest.TestCase):
    """The guard follows the repo of the edited file, `git -C`, `cd` and Bash writes (issue #117)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.bench, self.app = envfixture.build(self.base)
        self.other = self.base / "other"
        self.other.mkdir()
        git(self.other, "init", "-q")
        self.plain = self.base / "plain"
        self.plain.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def guard(self, mode, text, cwd):
        env = {k: v for k, v in os.environ.items() if k not in VALUES and k != "BENCH_PATH"}
        result = subprocess.run(
            [sys.executable, str(SCRIPT), mode, text, "--cwd", str(cwd)],
            capture_output=True,
            text=True,
            env=env,
        )
        return result.returncode, result.stdout

    def break_env(self):
        (self.app / ".env").unlink()

    def test_edit_follows_the_file_not_the_session_folder(self):
        self.break_env()
        code, out = self.guard("--check-edit", str(self.app / "pkg" / "a.py"), self.other)
        self.assertEqual(code, DENY, out)
        self.assertIn("env-check", out)

    def test_edit_in_the_session_repo_is_not_checked_with_the_wrong_layers(self):
        self.break_env()
        self.assertEqual(self.guard("--check-edit", str(self.other / "a.py"), self.app)[0], ALLOW)

    def test_edit_outside_every_repo_is_free(self):
        self.break_env()
        self.assertEqual(self.guard("--check-edit", str(self.plain / "notes.md"), self.app)[0], ALLOW)

    def test_new_file_in_a_new_folder_uses_the_repo_above(self):
        self.break_env()
        code, _ = self.guard("--check-edit", str(self.app / "new" / "deep" / "a.py"), self.other)
        self.assertEqual(code, DENY)

    def test_git_dash_c_reads_the_branch_of_that_repo(self):
        git(self.app, "checkout", "-q", "-b", "version-13")
        code, out = self.guard("--check", "git -C %s commit -m x" % self.app, self.other)
        self.assertEqual(code, DENY, out)
        self.assertIn("git-commit-on-protected-branch", out)

    def test_git_dash_c_on_a_feature_branch_is_allowed(self):
        self.assertEqual(self.guard("--check", "git -C %s commit -m x" % self.app, self.other)[0], ALLOW)

    def test_leading_cd_moves_the_check(self):
        git(self.app, "checkout", "-q", "-b", "version-13")
        code, _ = self.guard("--check", "cd %s && git commit -m x" % self.app, self.other)
        self.assertEqual(code, DENY)

    def test_sed_in_place_gets_the_env_check(self):
        self.break_env()
        for command in (
            "sed -i s/a/b/ %s" % (self.app / "pkg" / "a.py"),
            "sed -i -e s/a/b/ %s" % (self.app / "pkg" / "a.py"),
            "sed -i.bak s/a/b/ %s" % (self.app / "pkg" / "a.py"),
            "cd %s && sed -i s/a/b/ pkg/a.py" % self.app,
        ):
            self.assertEqual(self.guard("--check", command, self.other)[0], DENY, command)

    def test_redirect_and_tee_get_the_env_check(self):
        self.break_env()
        target = self.app / "pkg" / "a.py"
        for command in ("echo x > %s" % target, "echo x >> %s" % target, "echo x | tee %s" % target):
            self.assertEqual(self.guard("--check", command, self.other)[0], DENY, command)

    def test_bash_writes_pass_when_env_is_good_or_outside_a_repo(self):
        target = self.app / "pkg" / "a.py"
        self.assertEqual(self.guard("--check", "sed -i s/a/b/ %s" % target, self.other)[0], ALLOW)
        self.break_env()
        self.assertEqual(self.guard("--check", "echo x > %s" % (self.plain / "f.txt"), self.app)[0], ALLOW)
        self.assertEqual(self.guard("--check", "echo x > /dev/null", self.app)[0], ALLOW)
        self.assertEqual(self.guard("--check", "ls 2>&1", self.app)[0], ALLOW)
        self.assertEqual(self.guard("--check", "sed s/a/b/ %s" % target, self.other)[0], ALLOW)
        self.assertEqual(self.guard("--check", "echo x > %s" % (self.app / ".env"), self.other)[0], ALLOW)

    def test_bash_writes_get_the_linter_check(self):
        html, notes = self.app / "pkg" / "a.html", self.app / "pkg" / "notes.txt"
        for command in ("echo x > %s" % html, "sed -i s/a/b/ %s" % html, "echo x | tee %s" % notes):
            code, out = self.guard("--check", command, self.other)
            self.assertEqual(code, DENY, command)
            self.assertIn("linter", out)

    def test_bash_writes_with_a_linter_or_exempt_pass(self):
        for name in ("a.py", "patches.txt", "modules.txt", "x.csv"):
            target = self.app / "pkg" / name
            self.assertEqual(self.guard("--check", "echo x > %s" % target, self.other)[0], ALLOW, name)
        self.assertEqual(self.guard("--check", "echo x > /tmp/out.html", self.app)[0], ALLOW)

    def test_bench_rules_work_in_a_folder_without_settings(self):
        for command in (
            "bench --site dev.local migrate",
            "bench --site dev.local run-tests --app x",
            "bench --site dev.local backup",
            "bench update",
        ):
            self.assertEqual(self.guard("--check", command, self.plain)[0], DENY, command)
        allowed = "bench --site dev.local run-tests --skip-before-tests --skip-test-records"
        self.assertEqual(self.guard("--check", allowed, self.plain)[0], ALLOW)

    def test_tooling_repo_edit_gate(self):
        repo = self.base / "tool"
        (repo / "scripts").mkdir(parents=True)
        (repo / "scripts" / "guard.py").write_text("")
        (repo / ".pre-commit-config.yaml").write_text(envfixture.PRE_COMMIT)
        (repo / "ai-coding.json").write_text(
            json.dumps({"type": "tooling", "base_branch": "master", "protected_branches": ["master"]})
        )
        git(repo, "init", "-q")
        envfixture.write_gitignore(repo)
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n# pre-commit\n")
        hook.chmod(0o755)
        git(repo, "symbolic-ref", "HEAD", "refs/heads/master")
        sync = ROOT / "scripts" / "sync-settings.py"
        subprocess.run([sys.executable, str(sync), str(repo)], check=True, capture_output=True)
        code, out = self.guard("--check-edit", str(repo / "README.md"), self.other)
        self.assertEqual(code, DENY, out)
        self.assertIn("env-check", out)
        git(repo, "symbolic-ref", "HEAD", "refs/heads/docs/1-x")
        self.assertEqual(self.guard("--check-edit", str(repo / "README.md"), self.other)[0], ALLOW)


if __name__ == "__main__":
    unittest.main()
