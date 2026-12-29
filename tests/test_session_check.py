import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "session-check.py"


class SessionCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        (self.home / ".claude").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self):
        env = dict(
            os.environ,
            HOME=str(self.home),
            USERPROFILE=str(self.home),
            CLAUDE_PROJECT_DIR=str(self.home),
            AIC_LOG_DIRS=str(self.home / "log"),
        )
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--hook"], input="{}", capture_output=True, text=True, env=env
        )

    def test_missing_global_settings_are_reported_in_the_session_context(self):
        result = self.run_hook()
        self.assertEqual(result.returncode, 0)
        context = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(context["hookEventName"], "SessionStart")
        self.assertIn("sync-settings.py --global", context["additionalContext"])
        self.assertIn("before any other command", context["additionalContext"])

    def test_synced_global_settings_print_nothing(self):
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "sync-settings.py"), "--global"],
            env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)),
            check=True,
            capture_output=True,
        )
        result = self.run_hook()
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    @unittest.skipUnless(sys.platform.startswith("linux"), "log-check.py is for Linux")
    def test_big_log_is_reported_with_its_fix(self):
        (self.home / "log").mkdir()
        with (self.home / "log" / "worker.log").open("wb") as log:
            log.truncate(60 * 1024 * 1024)
        context = json.loads(self.run_hook().stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("worker.log: 60 MB", context)
        self.assertIn("Do not run", context)

    def test_enabled_but_uninstalled_plugin_is_reported(self):
        (self.home / ".claude" / "settings.json").write_text(
            json.dumps({"enabledPlugins": {"caveman@caveman": True, "off@x": False}})
        )
        (self.home / ".claude" / "plugins").mkdir()
        (self.home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"plugins": {}}))
        context = json.loads(self.run_hook().stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("claude plugin install caveman@caveman", context)
        self.assertNotIn("off@x", context)

    def test_hook_with_a_backslash_windows_path_is_reported(self):
        (self.home / ".claude" / "settings.json").write_text(
            json.dumps(
                {
                    "hooks": {
                        "PreToolUse": [
                            {
                                "hooks": [
                                    {"type": "command", "command": "C:\\npm\\caveman shrink-hook"},
                                    {"type": "command", "command": "C:/npm/caveman shrink-hook"},
                                ]
                            }
                        ]
                    }
                }
            )
        )
        context = json.loads(self.run_hook().stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("use `C:/npm/caveman shrink-hook`", context)
        self.assertEqual(context.count("backslash path"), 1)

    def test_disabled_caveman_is_reported(self):
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "sync-settings.py"), "--global"],
            env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)),
            check=True,
            capture_output=True,
        )
        path = self.home / ".claude" / "settings.json"
        data = json.loads(path.read_text())
        data["enabledPlugins"] = {"caveman@caveman": False}
        path.write_text(json.dumps(data))
        context = json.loads(self.run_hook().stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("sync-settings.py --global", context)


if __name__ == "__main__":
    unittest.main()
