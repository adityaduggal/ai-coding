import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("wait_alert", ROOT / "scripts" / "wait-alert.py")
wait_alert = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wait_alert)

SESSION = "8ad40e42-84c0-4e8b"
SECRET = "Which password do we use?"
PR = {
    "number": 50,
    "title": "feat: one (#12)",
    "state": "OPEN",
    "isDraft": True,
    "statusCheckRollup": [{"conclusion": "SUCCESS"}],
}


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home / ".config" / "aic-loop" / "telegram.env"
        self.config.parent.mkdir(parents=True)
        self.config.write_text("TELEGRAM_BOT_TOKEN=t\nTELEGRAM_CHAT_ID=42\n")
        self.sent, self.started, self.slept = [], [], []
        self.status = "waiting"
        self.prs = [PR]
        self.branch = "feat/12-one"
        self.during_sleep = lambda: None
        self.addCleanup(wait_alert.time.tzset)  # runs after the old TZ is back
        self.patch(mock.patch.dict(os.environ, HOME=str(self.home), TZ="Asia/Kolkata", CLAUDE_JOB_DIR=""))
        wait_alert.time.tzset()
        self.patch(mock.patch.object(wait_alert, "start_watcher", self.started.append))
        self.patch(mock.patch.object(wait_alert, "run", self.fake_run))
        self.patch(mock.patch.object(wait_alert.time, "sleep", self.sleep))
        self.patch(mock.patch.object(wait_alert.notify, "send", self.sent.append))

    def patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.during_sleep()

    def fake_run(self, command, cwd=None):
        if command[0] == "claude":
            return json.dumps([{"sessionId": SESSION, "status": self.status}] if self.status else [])
        if command[0] == "gh":
            return json.dumps(self.prs) if self.prs is not None else ""
        if command[:2] == ["git", "branch"]:
            return self.branch
        return "git@github.com:owner/some-repo.git" if "get-url" in command else "origin"

    def hook(self, event="PermissionRequest", **more):
        data = dict(session_id=SESSION, hook_event_name=event, cwd=str(self.home), **more)
        with mock.patch("sys.stdin", io.StringIO(json.dumps(data))):
            self.assertEqual(wait_alert.main([]), 0)

    def watch(self, number=0):
        self.assertEqual(wait_alert.main(["--watch", str(self.started[number])]), 0)


class HookTest(Case):
    def test_each_kind_of_wait_is_named(self):
        for tool, words in (
            ("Bash", "a permission"),
            ("AskUserQuestion", "a question"),
            ("ExitPlanMode", "a plan"),
        ):
            self.sent.clear()
            self.started.clear()
            self.status = "waiting"
            self.hook(tool_name=tool, tool_input={"question": SECRET})
            self.watch()
            self.assertIn("Waits for: " + words, self.sent[0])

    def test_the_end_of_an_answer_is_a_wait(self):
        self.hook("Stop", last_assistant_message=SECRET, background_tasks=[], session_crons=[])
        self.status = "idle"
        self.watch()
        self.assertIn("the work ended", self.sent[0])

    def test_the_text_of_the_session_is_not_saved_and_not_sent(self):
        self.hook(tool_name="AskUserQuestion", tool_input={"question": SECRET})
        self.assertNotIn("password", self.started[0].read_text())
        self.watch()
        self.assertNotIn("password", self.sent[0])

    def test_a_session_that_goes_on_by_itself_does_not_wait(self):
        for more in ({"background_tasks": [{"id": "1"}]}, {"session_crons": [{"id": "1"}]}):
            self.hook("Stop", background_tasks=[], session_crons=[])
            self.hook("Stop", **more)
            self.assertEqual(len(self.started), 1)
            self.watch()
            self.assertEqual(self.sent, [])
            self.started.clear()

    def test_a_permission_of_a_background_agent_stays_open(self):
        self.hook(tool_name="Bash")
        self.hook("Stop", background_tasks=[{"id": "1"}])
        self.watch()
        self.assertIn("a permission", self.sent[0])

    def test_an_answered_dialog_of_an_idle_session_is_no_wait(self):
        self.hook(tool_name="Bash")
        self.hook("Stop", background_tasks=[{"id": "1"}])
        self.status = "idle"
        self.watch()
        self.assertEqual(self.sent, [])

    def test_it_works_without_getuid_of_windows(self):
        code = "import os, runpy, sys; del os.getuid; sys.argv = ['x']; runpy.run_path(%r)"
        script = str(ROOT / "scripts" / "wait-alert.py")
        done = subprocess.run(["python3", "-c", code % script], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_without_telegram_nothing_happens(self):
        self.config.unlink()
        self.hook(tool_name="Bash")
        self.assertEqual(self.started, [])
        self.assertFalse(wait_alert.wait_file(SESSION).exists())

    def test_wrong_input_never_disturbs_the_session(self):
        for text in ("", "[]", "{}", "not json"):
            with mock.patch("sys.stdin", io.StringIO(text)), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(wait_alert.main([]), 0)
            self.assertEqual(out.getvalue(), "")


class WatchTest(Case):
    def test_no_message_before_2_minutes(self):
        self.during_sleep = lambda: self.assertEqual(self.sent, [])
        self.hook(tool_name="Bash")
        self.watch()
        self.assertEqual((self.slept, len(self.sent)), ([120], 1))

    def test_no_message_after_an_answer(self):
        for status in ("busy", None):
            self.hook(tool_name="Bash")
            self.status = status
            self.watch(-1)
        self.assertEqual(self.sent, [])

    def test_one_message_for_each_wait(self):
        self.hook(tool_name="Bash")
        self.hook(tool_name="Edit")
        self.watch(0)
        self.watch(1)
        self.assertEqual(len(self.sent), 1)
        self.hook(tool_name="Bash")
        self.watch(2)
        self.assertEqual(len(self.sent), 2)

    def test_a_new_wait_in_the_2_minutes_replaces_the_old_one(self):
        self.hook(tool_name="Bash")
        self.during_sleep = lambda: self.hook(tool_name="AskUserQuestion")
        self.watch(0)
        self.assertEqual(self.sent, [])
        self.during_sleep = lambda: None
        self.watch(1)
        self.assertIn("a question", self.sent[0])

    def test_nothing_stays_on_the_disk(self):
        self.hook(tool_name="Bash")
        self.watch()
        self.assertEqual(list(wait_alert.wait_file(SESSION).parent.iterdir()), [])

    def test_a_background_session_is_found_by_its_job(self):
        wait = {"session": "new-id", "job": "84c2d976", "kind": wait_alert.ENDED}
        row = {"id": "84c2d976", "sessionId": "old-id"}
        self.assertTrue(wait_alert.still_waits(wait, [dict(row, state="done")]))
        self.assertTrue(wait_alert.still_waits(wait, [dict(row, state="blocked")]))
        self.assertFalse(wait_alert.still_waits(wait, [dict(row, state="working", status="busy")]))
        self.assertFalse(wait_alert.still_waits(wait, [dict(row, id="other", state="done")]))
        # The owner ran /clear in it: the old wait is over.
        self.assertFalse(wait_alert.still_waits(wait, [dict(row, state="done", status="idle")]))


class MessageTest(Case):
    def message(self, **more):
        wait = {"session": SESSION, "kind": "a question", "since": 1798606992, "cwd": "/x", "transcript": ""}
        return wait_alert.message(dict(wait, job="84c2d976", **more))

    def test_it_holds_the_work_and_the_local_time(self):
        self.assertEqual(
            self.message().splitlines(),
            [
                "some-repo: waiting for your input since 2026-12-30 10:33 IST",
                "Waits for: a question",
                "Issue: #12",
                "PR: #50 feat: one (#12)",
                "Result: draft, checks passed",
                "Session: 84c2d976",
            ],
        )

    def test_after_the_worktree_the_branch_comes_from_the_transcript(self):
        self.branch = "master"
        path = self.home / "t.jsonl"
        path.write_text('{"gitBranch":"feat/11-old"}\n{"gitBranch":"fix/12-one"}\n{"gitBranch":"master"}\n')
        self.assertIn("Issue: #12", self.message(transcript=str(path)))

    def test_without_an_issue_it_says_only_who_waits(self):
        self.branch = "master"
        self.assertEqual(len(self.message().splitlines()), 3)

    def test_without_a_pull_request_or_github(self):
        self.prs = []
        self.assertIn("no pull request yet", self.message())
        self.prs = None
        self.assertNotIn("Result", self.message())

    def test_the_result(self):
        for changes, words in (
            ({"state": "MERGED"}, "merged"),
            ({"state": "CLOSED"}, "closed without a merge"),
            ({"isDraft": False}, "ready, checks passed"),
            ({"statusCheckRollup": [{"conclusion": "FAILURE"}, {"conclusion": ""}]}, "draft, checks failed"),
            ({"statusCheckRollup": [{"conclusion": ""}]}, "draft, checks not finished"),
            ({"statusCheckRollup": []}, "draft, checks not finished"),
            ({"statusCheckRollup": [{"state": "SUCCESS"}]}, "draft, checks passed"),
        ):
            self.assertEqual(wait_alert.result(dict(PR, **changes)), words)


class ProcessTest(unittest.TestCase):
    def test_the_hook_returns_at_once(self):
        with tempfile.TemporaryDirectory() as home:
            config = Path(home) / ".config" / "aic-loop" / "telegram.env"
            config.parent.mkdir(parents=True)
            config.write_text("TELEGRAM_BOT_TOKEN=t\nTELEGRAM_CHAT_ID=42\n")
            data = json.dumps({"session_id": SESSION, "hook_event_name": "Stop", "cwd": home})
            fake = Path(home) / "sleep.py"  # stands in for the 2-minute process
            fake.write_text(
                "import importlib.util, sys\n"
                "spec = importlib.util.spec_from_file_location('w', %r)\n"
                "w = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(w)\n"
                "w.__file__ = %r\nsys.exit(w.main([]))\n"
                % (str(ROOT / "scripts" / "wait-alert.py"), str(Path(home) / "none.py"))
            )
            done = subprocess.run(
                ["python3", str(fake)],
                input=data,
                capture_output=True,
                text=True,
                timeout=20,
                env=dict(os.environ, HOME=home),
            )
            self.assertEqual((done.returncode, done.stdout), (0, ""))
            self.assertTrue(list((Path(home) / ".local/state/aic-loop/waits").iterdir()))


if __name__ == "__main__":
    unittest.main()
