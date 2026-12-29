import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "loop-usage.py"


NOW = int(time.time())


def event(five=0.1, week=0.0):
    """The output of claude, 2.5 hours before the 5-hour reset and at half of the week."""
    windows = {
        "five_hour": {"utilization": five, "resetsAt": NOW + 9000},
        "seven_day": {"utilization": week, "resetsAt": NOW + 302400},
    }
    info = {"isUsingOverage": False, "unifiedWindows": windows}
    return json.dumps({"type": "rate_limit_event", "rate_limit_info": info})


class LoopUsageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.log = self.base / "state" / "usage.jsonl"
        self.called = self.base / "called"
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.login({"loggedIn": True, "loginExpiresAt": None})
        self.fake_claude(event())

    def login(self, status):
        (self.base / "status").write_text(json.dumps(status))

    def fake_claude(self, output):
        (self.base / "output").write_text(output + "\n")
        fake = self.bin / "claude"
        fake.write_text(
            '#!/bin/sh\nif [ "$1" = auth ]; then cat %s; exit; fi\necho "$@" > %s\ncat %s\n'
            % (self.base / "status", self.called, self.base / "output")
        )
        fake.chmod(0o755)

    def run_script(self, *args, path=None, **extra):
        env = {
            key: value for key, value in os.environ.items() if not key.startswith(("ANTHROPIC_", "TELEGRAM_"))
        }
        env.update(
            PATH=path or "%s:/usr/bin:/bin" % self.bin,
            AIC_LOOP_LOG=str(self.log),
            HOME=str(self.base),
            **extra,
        )
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)

    def records(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_may_start_and_writes_one_record(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("start: yes ("), result.stdout)
        self.assertEqual(len(result.stdout.splitlines()), 1)
        (record,) = self.records()
        self.assertEqual(
            set(record),
            {"at", "kind", "five_hour", "five_hour_resets_at", "seven_day", "seven_day_resets_at"},
        )
        self.assertEqual((record["kind"], record["five_hour"], record["seven_day"]), ("check", 10.0, 0.0))

    def test_uses_the_small_model_without_the_settings_of_the_user(self):
        self.run_script()
        arguments = self.called.read_text()
        self.assertIn("--model claude-haiku-5-5", arguments)
        self.assertIn("--setting-sources  --strict-mcp-config --tools  --disable-slash", arguments)

    def test_may_not_start(self):
        self.fake_claude(event(week=0.6))
        result = self.run_script()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertTrue(result.stdout.startswith("start: no (weekly 60%"), result.stdout)
        self.assertEqual(len(self.records()), 1)

    def test_compares_with_the_last_record(self):
        self.assertEqual(self.run_script().returncode, 0)
        self.fake_claude(event(five=0.2))
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("owner", result.stdout)

    def test_skips_damaged_lines_in_the_log(self):
        self.log.parent.mkdir()
        self.log.write_text('{"at": 1, "ki\n[]\n{"kind": "check"}\n{"kind": "task", "five_hour": 1}\n')
        self.assertEqual(self.run_script().returncode, 0)

    def test_unreadable_usage(self):
        self.fake_claude("")
        result = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn("no rate limit event", result.stderr)
        self.assertFalse(self.log.exists())

    def test_no_claude(self):
        result = self.run_script(path="/nonexistent")
        self.assertEqual(result.returncode, 2)
        self.assertIn("claude", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_finds_claude_in_the_home_folder_under_cron(self):
        home_bin = self.base / ".local" / "bin"
        home_bin.mkdir(parents=True)
        (self.bin / "claude").rename(home_bin / "claude")
        self.assertEqual(self.run_script(path="/usr/bin:/bin").returncode, 0)

    def test_refuses_an_api_key(self):
        result = self.run_script(ANTHROPIC_API_KEY="x")
        self.assertEqual(result.returncode, 2)
        self.assertIn("ANTHROPIC_API_KEY", result.stderr)
        self.assertFalse(self.called.exists())

    def test_unreadable_characters_in_the_log(self):
        self.assertEqual(self.run_script().returncode, 0)
        with self.log.open("ab") as log:
            log.write(b"\x00\xff\xfe\n")
        self.fake_claude(event(five=0.2))
        result = self.run_script()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("owner", result.stdout)

    def test_half_a_line_does_not_damage_the_next_record(self):
        self.log.parent.mkdir()
        self.log.write_text('{"kind": "che')
        self.run_script()
        self.assertEqual(json.loads(self.log.read_text().splitlines()[1])["kind"], "check")

    def test_log_keeps_only_the_last_1000_lines(self):
        self.assertEqual(self.run_script().returncode, 0)
        record = self.log.read_text()
        self.log.write_text("old\n" + record * 1000)
        self.assertEqual(self.run_script().returncode, 0)
        lines = self.log.read_text().splitlines()
        self.assertEqual(len(lines), 1000)
        self.assertNotIn("old", lines)
        self.assertGreaterEqual(json.loads(lines[-1])["at"], json.loads(record)["at"])
        self.assertEqual([path.name for path in self.log.parent.iterdir()], ["usage.jsonl"])

    def test_log_that_cannot_be_written(self):
        self.log.parent.write_text("a file, not a folder")
        self.assert_error("FileExistsError")

    def test_broken_python_setup(self):
        broken = self.base / "broken"
        broken.mkdir()
        (broken / "yaml.py").write_text("raise ImportError('no yaml')\n")
        self.assert_error("no yaml", PYTHONPATH=str(broken))

    def test_logged_out(self):
        self.login({"loggedIn": False, "loginExpiresAt": None})
        self.assert_error("claude auth login")
        self.assertFalse(self.called.exists())

    def test_login_that_ends_soon_warns_and_still_checks(self):
        soon = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW + 86400))
        self.login({"loggedIn": True, "loginExpiresAt": soon})
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("claude auth login", result.stderr)

    def assert_error(self, text, **env):
        """Exit 2, the reason, a try to alert the owner, and no traceback."""
        result = self.run_script(**env)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(text, result.stderr)
        self.assertIn("telegram.env", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_unknown_argument_makes_no_check(self):
        result = self.run_script("--test-alerts")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--test-alert", result.stderr)
        self.assertFalse(self.called.exists())

    def test_claude_hangs(self):
        spec = importlib.util.spec_from_file_location("loop_usage", str(SCRIPT))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        login = subprocess.CompletedProcess([], 0, stdout='{"loggedIn": true, "loginExpiresAt": null}')
        hang = [login, subprocess.TimeoutExpired("claude", 60)]
        env = {"AIC_LOOP_LOG": str(self.log), "ANTHROPIC_API_KEY": "", "HOME": str(self.base)}
        with mock.patch.dict(os.environ, env), mock.patch.object(subprocess, "run", side_effect=hang):
            with contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(module.main([]), 2)
        self.assertIn("60 seconds", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
