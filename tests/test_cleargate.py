import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import envfixture  # noqa: E402
from envfixture import VALUES  # noqa: E402


class ClearGateTest(unittest.TestCase):
    """After a merge the agent stops until /clear, or until the user says to go on without it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.bench, self.repo = envfixture.build(tmp.name)
        self.merged(hours_ago=1)

    def merged(self, hours_ago):
        at = (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
        gh = self.base / "gh"
        prs = json.dumps([{"number": 64, "mergedAt": at}])
        gh.write_text("#!/bin/sh\ncase \"$*\" in\n*'pr list'*) echo '%s';;\n*) echo true;;\nesac\n" % prs)
        gh.chmod(0o755)

    def run_hook(self, script, *args, session="s1", **data):
        env = {key: value for key, value in os.environ.items() if key not in VALUES and key != "BENCH_PATH"}
        env.update(
            ENV_PROMPT_STATE=str(self.base / "state"),
            ENV_PROMPT_GH=str(self.base / "gh"),
            GH_SSH_CMD="true",
            HOME=str(self.base),
            AIC_LOG_DIRS=str(self.base / "log"),
        )
        payload = json.dumps(dict({"cwd": str(self.repo), "session_id": session}, **data))
        command = [sys.executable, str(ROOT / "scripts" / script), *args]
        result = subprocess.run(command, input=payload, capture_output=True, text=True, env=env)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return json.loads(result.stdout).get("hookSpecificOutput", {}) if result.stdout else {}

    def prompt(self, text, **more):
        return self.run_hook("env-prompt.py", prompt=text, **more).get("additionalContext", "")

    def guard(self, tool, session="s1", **tool_input):
        output = self.run_hook("guard.py", session=session, tool_name=tool, tool_input=tool_input)
        return output.get("permissionDecision", "allow"), output.get("permissionDecisionReason", "")

    def blocked(self, tool, **tool_input):
        decision, reason = self.guard(tool, **tool_input)
        return decision == "deny" and "[clear-first]" in reason

    def test_new_work_is_blocked_after_a_merge(self):
        self.assertFalse(self.blocked("EnterWorktree", name="x"))
        self.assertIn("HARD STOP", self.prompt("merged, start #147"))
        self.assertTrue(self.blocked("EnterWorktree", name="x"))
        self.assertTrue(self.blocked("Edit", file_path=str(self.repo / "a.py")))
        self.assertTrue(self.blocked("Bash", command="git commit -m x"))
        self.assertTrue(self.blocked("Bash", command="timeout 60 git switch -c feat/1-x"))

    def test_after_merge_steps_still_run(self):
        self.prompt("merged")
        for command in (
            "python3 scripts/after-merge.py 64",
            "gh issue comment 5 --body x",
            "git fetch --prune",
        ):
            self.assertFalse(self.blocked("Bash", command=command), command)
        self.assertFalse(self.blocked("Edit", file_path=str(self.base / "memory" / "note.md")))

    def test_every_prompt_asks_again(self):
        self.prompt("merged")
        for text in ("ok", "now plan phase 2", "clear explanation please"):
            self.assertIn("/clear", self.prompt(text), text)
        self.assertTrue(self.blocked("EnterWorktree", name="x"))

    def test_user_can_say_to_go_on(self):
        for text in ("continue without clear", "go on without clearing", "skip /clear", "no clear, go on"):
            with self.subTest(text):
                session = "s-" + text
                self.prompt("merged", session=session)
                self.assertNotIn("HARD STOP", self.prompt(text, session=session))
                self.assertEqual(self.guard("EnterWorktree", session=session, name="x")[0], "allow")
                self.assertNotIn("HARD STOP", self.prompt("next", session=session))

    def test_a_new_session_is_free(self):
        self.prompt("merged")
        self.assertEqual(self.guard("EnterWorktree", session="s2", name="x")[0], "allow")

    def test_clear_with_the_same_session_id_is_free(self):
        self.prompt("merged")
        self.run_hook("session-check.py", "--hook", source="resume")
        self.assertTrue(self.blocked("EnterWorktree", name="x"))
        self.run_hook("session-check.py", "--hook", source="clear")
        self.assertFalse(self.blocked("EnterWorktree", name="x"))

    def test_old_merge_does_not_stop_the_work(self):
        self.merged(hours_ago=30)
        self.assertNotIn("HARD STOP", self.prompt("why are these cells merged?"))
        self.assertFalse(self.blocked("EnterWorktree", name="x"))


if __name__ == "__main__":
    unittest.main()
