import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import transcripts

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


class PromptTest(unittest.TestCase):
    """--prompt: ask for ExitWorktree only at the first prompt after /clear, in a worktree."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def run_prompt(self, payload):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--prompt"], input=payload, capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0)
        return result.stdout

    def output(self, *rows):
        transcripts.write(self.path, *rows)
        return self.run_prompt(json.dumps({"transcript_path": str(self.path)}))

    def test_after_clear_in_a_worktree_asks_to_exit(self):
        context = json.loads(self.output(transcripts.IN_WORKTREE, transcripts.CLEAR))["hookSpecificOutput"]
        self.assertEqual(context["hookEventName"], "UserPromptSubmit")
        self.assertIn("`ExitWorktree` (action `keep`) first", context["additionalContext"])

    def test_clear_with_list_content_counts(self):
        clear = {
            "type": "user",
            "message": {"content": [{"type": "text", "text": "<command-name>/clear</command-name>"}]},
        }
        self.assertIn("ExitWorktree", self.output(transcripts.IN_WORKTREE, clear))

    def test_no_worktree_prints_nothing(self):
        self.assertEqual(self.output(transcripts.CLEAR), "")
        self.assertEqual(self.output(transcripts.IN_WORKTREE, transcripts.LEFT, transcripts.CLEAR), "")

    def test_no_clear_prints_nothing(self):
        self.assertEqual(self.output(transcripts.IN_WORKTREE), "")

    def test_later_prompt_prints_nothing(self):
        self.assertEqual(self.output(transcripts.IN_WORKTREE, transcripts.CLEAR, transcripts.ASSISTANT), "")

    def test_bad_input_prints_nothing(self):
        self.assertEqual(self.run_prompt("not json"), "")
        self.assertEqual(self.run_prompt("{}"), "")
        self.assertEqual(self.run_prompt(json.dumps({"transcript_path": str(self.path)})), "")


if __name__ == "__main__":
    unittest.main()
