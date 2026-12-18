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
        env = dict(os.environ, HOME=str(self.home), CLAUDE_PROJECT_DIR=str(self.home))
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
            env=dict(os.environ, HOME=str(self.home)),
            check=True,
            capture_output=True,
        )
        result = self.run_hook()
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_disabled_caveman_is_reported(self):
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "sync-settings.py"), "--global"],
            env=dict(os.environ, HOME=str(self.home)),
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
