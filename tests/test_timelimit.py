import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import guard  # noqa: E402
import timelimit  # noqa: E402


def check(command, background=False):
    return timelimit.check(command, background, guard.raw_segments)


class CheckTest(unittest.TestCase):
    def test_long_commands_need_a_limit(self):
        for command in (
            "python3 -m pytest tests -q",
            "python3 -m unittest discover -s tests",
            "cd x && FOO=1 pytest tests | tail -3",
            "uv run --no-project python -m pytest tests",
            "bench build",
            "bench get-app x",
            "pre-commit run --all-files",
            "npm ci",
            "yarn build",
            "claude -p hello",
            "tail -f x.log",
            "for f in a b; do pytest $f; done",
            "if true; then ./env/bin/python -m unittest; fi",
            "sudo -u frappe bench build",
            "~/v12/env/bin/bench --site a --verbose install-app b",
            "bash -c 'cd x && pytest'",
        ):
            with self.subTest(command):
                problem, _ = check(command)
                self.assertIn("timeout", problem or "")

    def test_short_commands_need_none(self):
        for command in (
            "git status",
            "grep -rn pytest docs",
            "bench --version",
            "claude --version",
            "claude auth status --json",
            "tail -20 x.log",
            "npm --version",
            "git commit -m 'run pytest and bench migrate'",
            "bench --site a mariadb -e 'update tabItem set build = 1'",
            "bench --site a execute x.update",
            "pytest --version",
            "command -v pytest",
            "npm run ci-lint",
            "npm test -- --help",
        ):
            with self.subTest(command):
                self.assertEqual(check(command), (None, None))

    def test_limit_is_accepted(self):
        for command, seconds in (
            ("timeout 180 python3 -m pytest tests", 180),
            ("timeout 3m pytest", 180),
            ("timeout -k 5 -s KILL 60 pytest", 60),
            ("timeout --kill-after=5 60 pytest", 60),
            ("X=1 timeout 10m bench build", 600),
            ("timeout 5 git fetch && timeout 90 npm ci", 90),
            ("timeout 60 bash -c 'pytest tests'", 60),
            ("sudo timeout 60 nice -n 5 pytest", 60),
        ):
            with self.subTest(command):
                self.assertEqual(check(command), (None, seconds))

    def test_limit_that_is_too_high(self):
        self.assertIn("180", check("timeout 181 pytest")[0])
        self.assertIn("600", check("timeout 1h bench build")[0])
        self.assertIn("0 means no limit", check("timeout 0 bench build")[0])
        for wrapped in ("nice pytest", "bash -c pytest", "env X=1 pytest"):
            self.assertIn("180", check("timeout 600 " + wrapped)[0], wrapped)
        self.assertIn("600", check("timeout 601 ./job.sh")[0])

    def test_background_command_needs_a_limit(self):
        self.assertIn("timeout 600", check("./job.sh", background=True)[0])
        self.assertEqual(check("timeout 600 ./job.sh", background=True), (None, 600))


class NoticeTest(unittest.TestCase):
    def test_rounds_up(self):
        self.assertIn("at most 3 min", timelimit.notice(150, "x"))
        self.assertEqual(timelimit.notice(59, "x"), "")


class WrappedCommandTest(unittest.TestCase):
    """A wrapper such as timeout must not hide a command from the other rules."""

    def test_guard_sees_the_command_behind_the_wrapper(self):
        for command in (
            "git push origin master",
            "gh pr ready 5",
        ):
            for wrapper in (
                "timeout 60 %s",
                "timeout -k 5 -s KILL 1m %s",
                "nice -n 5 %s",
                "sudo -u me %s",
                "env -u A B=1 %s",
                "sudo timeout 60 env X=1 %s",
                "timeout 60 bash -c '%s'",
                "for i in 1; do %s; done",
                "if true; then %s; fi",
                "! %s",
            ):
                with self.subTest(wrapper % command):
                    self.assertEqual(guard.check_command(wrapper % command, str(ROOT))[0], "deny")


class UserOnlyTest(unittest.TestCase):
    """The user runs these. A wrapper or a time limit does not change that."""

    def test_denied_in_every_form(self):
        for command in (
            "bench migrate",
            "bench --site a backup",
            "rm -rf /tmp/x",
            "rm -fr build",
            "rm -r $CLAUDE_JOB_DIR/tmp/x",
            "rm --recursive x",
            "rm x -R",
            "find . -name x -exec rm -rf {} +",
            "ls | xargs rm -rf",
            "Remove-Item -Recurse -Force x",
        ):
            for wrapper in ("%s", "timeout 60 %s", "sudo %s", "cd /tmp && %s"):
                with self.subTest(wrapper % command):
                    self.assertEqual(guard.check_command(wrapper % command, str(ROOT))[0], "deny")

    def test_message_does_not_offer_a_time_limit(self):
        self.assertNotIn("timeout", guard.check_command("bench migrate", str(ROOT))[1])
        self.assertEqual(check("bench migrate"), (None, None))

    def test_single_file_may_be_removed(self):
        for command in ("rm a.txt", "rm -f /tmp/a.txt", "rmdir empty", "grep -r rm docs"):
            self.assertEqual(guard.check_command(command, "/tmp")[0], "allow", command)


class HookTest(unittest.TestCase):
    def hook(self, tool="Bash", **tool_input):
        with tempfile.TemporaryDirectory() as folder:
            data = json.dumps({"cwd": folder, "tool_name": tool, "tool_input": tool_input})
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "guard.py")],
                input=data,
                capture_output=True,
                text=True,
            )
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return json.loads(result.stdout) if result.stdout else {}

    def test_denies_in_any_folder_with_the_fix(self):
        output = self.hook(command="pytest tests")["hookSpecificOutput"]
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertIn("[time-limit]", output["permissionDecisionReason"])
        self.assertIn("timeout 180", output["permissionDecisionReason"])

    def test_tells_the_user_before_a_long_command(self):
        output = self.hook(command="timeout 180 pytest tests", description="Run all tests")
        self.assertEqual(output, {"systemMessage": "Running, at most 3 min: Run all tests"})

    def test_says_nothing_for_a_short_command(self):
        self.assertEqual(self.hook(command="git status", description="Show status"), {})
        self.assertEqual(self.hook(command="timeout 20 git fetch", description="Fetch"), {})

    def test_says_nothing_when_the_user_is_asked(self):
        with mock.patch.object(guard, "check_command", return_value=("ask", "sure?")):
            data = {"cwd": "/", "tool_name": "Bash", "tool_input": {"command": "timeout 90 x"}}
            with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(data))):
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    guard.hook()
        self.assertNotIn("systemMessage", json.loads(stdout.getvalue()))

    def test_other_shell_is_not_checked(self):
        self.assertEqual(self.hook(tool="PowerShell", command="pytest tests"), {})

    def test_machine_without_the_timeout_command(self):
        with mock.patch.object(timelimit.shutil, "which", return_value=None):
            self.assertEqual(check("pytest"), (None, None))


class RunTestsTest(unittest.TestCase):
    def run_code(self, limit, code):
        spec = importlib.util.spec_from_file_location("run_tests", str(ROOT / "scripts" / "run-tests.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            status = module.run([sys.executable, "-c", code], limit)
        return status, stderr.getvalue()

    def test_gives_the_result_of_the_tests(self):
        self.assertEqual(self.run_code(10, "raise SystemExit(3)"), (3, ""))

    def test_stops_the_tests_and_their_children_at_the_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            late = Path(folder) / "late"
            child = "import time; time.sleep(3); open(%r, 'w')" % str(late)
            code = "import subprocess, sys; subprocess.run([sys.executable, '-c', %r])" % child
            status, stderr = self.run_code(1, code)
            self.assertEqual(status, 124)
            self.assertIn("stopped after 1 seconds", stderr)
            time.sleep(3)
            self.assertFalse(late.exists(), "the child process went on")


class WorkflowTest(unittest.TestCase):
    def test_every_ci_job_has_a_time_limit(self):
        files = list((ROOT / ".github" / "workflows").glob("*.yml")) + list(ROOT.glob("templates/**/*.yml"))
        for path in files:
            data = yaml.safe_load(path.read_text())
            for name, job in ((data or {}).get("jobs") or {}).items() if isinstance(data, dict) else ():
                if "runs-on" in job:
                    with self.subTest("%s: %s" % (path.name, name)):
                        self.assertLessEqual(job.get("timeout-minutes", 360), 20)


class SettingsTest(unittest.TestCase):
    def test_a_long_command_leaves_the_chat_free(self):
        layers = json.loads((ROOT / "standards" / "claude-settings.json").read_text())["layers"]
        self.assertEqual(layers["global"]["env"]["CLAUDE_CODE_AUTO_BACKGROUND_TIMEOUT_MS"], "60000")


if __name__ == "__main__":
    unittest.main()
