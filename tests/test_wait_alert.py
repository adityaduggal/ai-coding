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
        self.sent, self.started = [], []
        self.now = self.start = 1798606992  # 10:33 IST
        self.rows = {"status": "waiting"}
        self.prs = [PR]
        self.branch = "feat/12-one"
        self.addCleanup(wait_alert.time.tzset)  # runs after the old TZ is back
        self.patch(mock.patch.dict(os.environ, HOME=str(self.home), TZ="Asia/Kolkata", CLAUDE_JOB_DIR=""))
        self.limits, self.processes, self.failures = None, [], 0
        self.patch(mock.patch.object(wait_alert.runstats, "read_limits", lambda: self.limits))
        self.patch(mock.patch.object(wait_alert, "start", self.processes.append))
        wait_alert.time.tzset()
        for target, name, value in (
            (wait_alert, "start_watcher", lambda: self.started.append(1)),
            (wait_alert, "run", self.fake_run),
            (wait_alert.time, "time", lambda: self.now),
            (wait_alert.time, "sleep", self.sleep),
            (wait_alert.notify, "send", self.send),
        ):
            self.patch(mock.patch.object(target, name, value))

    def patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def sleep(self, seconds):
        self.now += seconds

    def send(self, text):
        if self.failures:
            self.failures -= 1
            return False
        self.sent.append((round((self.now - self.start) / 60), text))
        return True

    def fake_run(self, command, cwd=None):
        if command[0] == "claude":
            if self.rows is None:
                return ""
            return json.dumps([dict(self.rows, sessionId=s) for s in (SESSION, "other")])
        if command[0] == "gh":
            return json.dumps(self.prs) if self.prs is not None else ""
        if command[:2] == ["git", "branch"]:
            return self.branch
        return "git@github.com:owner/some-repo.git" if "get-url" in command else "origin"

    def hook(self, event="PermissionRequest", session=SESSION, **more):
        data = dict(session_id=session, hook_event_name=event, cwd=str(self.home), **more)
        with mock.patch("sys.stdin", io.StringIO(json.dumps(data))):
            self.assertEqual(wait_alert.main([]), 0)

    def stop(self, answer="Text", **more):
        self.rows = {"status": "idle"}
        self.hook("Stop", last_assistant_message=answer, **more)

    def watch(self):
        self.assertEqual(wait_alert.main(["--watch"]), 0)

    def minutes(self):
        return [minute for minute, _ in self.sent]

    def texts(self):
        return "\n".join(text for _, text in self.sent)

    def log(self):
        path = wait_alert.state_dir() / "wait.log"
        return path.read_text() if path.exists() else ""


class ReminderTest(Case):
    def test_finished_work_is_told_once_and_not_reminded(self):
        self.stop("All good.\nresult: it works\nShall I also tidy up?")
        self.watch()
        self.assertEqual(self.minutes(), [0])
        self.assertIn("✅ <b>Work done</b>", self.texts())
        self.assertEqual(wait_alert.read_waits(), [])

    def test_a_result_with_a_question_is_told_and_then_reminded(self):
        self.stop("result: it works\nneeds input: which one?")
        self.watch()
        self.assertEqual(self.minutes(), [0, 2, 12, 22, 32, 42, 52, 62])
        heads = [text.splitlines()[0] for _, text in self.sent]
        self.assertEqual(heads[0], "✅ <b>Work done</b>")
        self.assertEqual(heads[1], "⏳ <b>Waiting for your input</b>")
        self.assertEqual(heads[2], "⏳ <b>Still waiting, reminder 1</b>")
        self.assertIn("Last reminder", heads[-1])
        self.assertEqual(wait_alert.read_waits(), [])

    def test_work_done_shows_the_limits_and_what_this_session_used(self):
        self.limits = {"five_hour": [25, 100], "seven_day": [11, 200]}
        self.hook("UserPromptSubmit", prompt="start")
        self.assertEqual(self.processes, [["--limits", SESSION]])
        self.assertEqual(wait_alert.main(["--limits", SESSION]), 0)
        self.hook("UserPromptSubmit", prompt="next")
        self.assertEqual(len(self.processes), 1)  # once for each session
        self.limits = {"five_hour": [31, 100], "seven_day": [12, 200]}
        self.stop("result: ok")
        self.watch()
        self.assertIn("5-hour limit 31% (+6), week 12% (+1)", self.sent[0][1])

    def test_a_failed_work_done_is_sent_again(self):
        self.failures = 2
        self.stop("result: ok")
        self.watch()
        self.assertEqual(self.texts().count("Work done"), 1)
        self.assertEqual(self.minutes()[0], 1)

    def test_a_new_wait_next_to_a_last_reminder(self):
        self.stop(session="a")
        with mock.patch.object(wait_alert.time, "sleep", self.sleep):
            path = wait_alert.wait_file("a")
            wait = wait_alert.read_wait(path)
            self.now = self.start + 62 * 60
            wait_alert.save(path, dict(wait, sent=6))
            wait_alert.save(wait_alert.wait_file("b"), dict(wait, session="b", since=self.now - 120))
            self.rows = {"status": "idle"}
            with mock.patch.object(
                wait_alert, "sessions", lambda: [{"status": "idle", "sessionId": s} for s in "ab"]
            ):
                wait_alert.tick()
        self.assertEqual([each["sent"] for _, each in wait_alert.read_waits()], [1])

    def test_a_plain_answer_is_only_reminded(self):
        self.stop()
        self.watch()
        self.assertEqual(self.minutes(), [2, 12, 22, 32, 42, 52, 62])

    def test_a_permission_has_its_own_first_message(self):
        self.hook(tool_name="Bash")
        self.watch()
        self.assertEqual(self.minutes(), [2, 12, 22, 32, 42, 52, 62])
        self.assertIn("🔐 <b>Waits for a permission</b>", self.sent[0][1])
        self.assertIn("Still waiting", self.sent[1][1])

    def test_the_text_of_the_session_is_not_saved_and_not_sent(self):
        self.hook(tool_name="AskUserQuestion", tool_input={"question": SECRET})
        self.assertNotIn("password", wait_alert.wait_file(SESSION).read_text())
        self.watch()
        self.assertNotIn("password", self.texts())
        self.assertIn("Waits for: a question", self.texts())

    def test_a_message_of_the_owner_ends_the_wait(self):
        self.stop()
        self.hook("UserPromptSubmit", prompt="stop")
        self.watch()
        self.assertEqual(self.sent, [])

    def test_a_task_notification_does_not(self):
        self.stop()
        self.hook("UserPromptSubmit", prompt="<task-notification>\nx")
        self.assertEqual(len(wait_alert.read_waits()), 1)

    def test_an_answer_stops_the_reminders(self):
        self.hook(tool_name="Bash")
        self.rows = {"status": "busy"}
        self.watch()
        self.assertEqual(self.sent, [])
        self.assertIn("no longer waits", self.log())

    def test_no_reminder_at_night_but_work_done_comes(self):
        self.now = self.start = 1798606992 + 12 * 3600  # 22:33 IST
        self.stop("result: ok\nneeds input: which one?")
        self.watch()
        self.assertEqual(self.minutes(), [0])
        self.assertIn("night", self.log())

    def test_one_reminder_lists_all_sessions(self):
        self.stop()
        self.now += 60
        self.stop(session="other")
        self.watch()
        # The second session has not waited 2 minutes at the first reminder. From then on they are
        # one, and the second has one reminder left after the first is done.
        self.assertEqual(self.minutes(), [2, 3, 12, 22, 32, 42, 52, 62, 72])
        for _, text in self.sent[1:-1]:
            self.assertIn("2 sessions wait", text)

    def test_a_second_stop_keeps_the_wait(self):
        self.stop("result: ok")
        with mock.patch.object(wait_alert.time, "sleep", side_effect=KeyboardInterrupt):
            with contextlib.suppress(KeyboardInterrupt):
                self.watch()
        self.stop("result: ok again")
        self.watch()
        self.assertEqual(self.texts().count("Work done"), 1)

    def test_a_question_after_finished_work_is_reminded_from_its_own_time(self):
        self.stop("result: ok")
        self.watch()
        self.now += 3600
        asked = len(self.sent)
        self.stop("needs input: which one?")
        self.watch()
        self.assertEqual(self.minutes()[asked], 62)
        self.assertEqual(self.texts().count("Work done"), 1)

    def test_background_work_without_a_result_line_is_logged(self):
        self.stop(background_tasks=[{"id": "1"}])
        self.assertEqual(wait_alert.read_waits(), [])
        self.assertIn("1 background tasks run", self.log())

    def test_a_result_or_a_question_counts_also_with_background_work(self):
        for answer in ("result: ok", "needs input: which one?"):
            wait_alert.wait_file(SESSION).unlink(missing_ok=True)
            self.stop(answer, background_tasks=[{"id": "1"}])
            self.assertEqual(len(wait_alert.read_waits()), 1, answer)

    def test_a_permission_of_a_background_agent_stays_open(self):
        self.hook(tool_name="Bash")
        self.hook("Stop", background_tasks=[{"id": "1"}])
        self.assertEqual(len(wait_alert.read_waits()), 1)

    def test_without_an_answer_of_claude_no_reminder_is_sent(self):
        self.stop()
        self.rows = None
        self.watch()
        self.assertEqual(self.sent, [])
        self.assertIn("did not answer", self.log())

    def test_only_one_watcher_runs(self):
        self.stop()
        with wait_alert.take_lock():
            self.watch()
        self.assertEqual(self.sent, [])

    def test_a_background_session_is_found_by_its_job(self):
        wait = {"session": "new-id", "job": "84c2d976", "kind": wait_alert.ENDED}
        row = {"id": "84c2d976", "sessionId": "old-id"}
        self.assertTrue(wait_alert.still_waits(wait, [dict(row, state="done")]))
        self.assertTrue(wait_alert.still_waits(wait, [dict(row, state="blocked")]))
        self.assertFalse(wait_alert.still_waits(wait, [dict(row, state="working", status="busy")]))
        self.assertFalse(wait_alert.still_waits(wait, [dict(row, id="other", state="done")]))
        # The owner ran /clear in it: the old wait is over.
        self.assertFalse(wait_alert.still_waits(wait, [dict(row, state="done", status="idle")]))
        # It needs the owner while a background shell keeps it busy.
        for state in ("blocked", "done"):
            busy = dict(row, sessionId="new-id", status="busy", state=state)
            self.assertTrue(wait_alert.still_waits(wait, [busy]), state)


class HookTest(Case):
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

    def test_the_log_has_a_limit(self):
        for number in range(wait_alert.LOG_LINES + 5):
            wait_alert.log(str(number))
        self.assertEqual(len(self.log().splitlines()), wait_alert.LOG_LINES)


class MessageTest(Case):
    def message(self, **more):
        wait = {"session": SESSION, "kind": "a question", "since": 1798606992, "cwd": "/x", "transcript": ""}
        return wait_alert.message("input", [dict(wait, **{"job": "84c2d976", **more})])

    def test_the_session_has_its_name(self):
        self.rows = {"id": "84c2d976", "name": "aic-issue-approval"}
        self.assertIn("Session: aic-issue-approval, since", self.message())

    def test_after_clear_the_job_finds_the_name(self):
        row = {"id": "84c2d976", "sessionId": "new-id", "name": "aic-after-clear"}
        other = {"sessionId": SESSION, "name": "aic-other"}
        with mock.patch.object(wait_alert, "sessions", lambda: [other, row]):
            self.assertIn("Session: aic-after-clear,", self.message())

    def test_without_a_name_or_an_answer_it_has_the_short_id(self):
        for rows in ({"id": "84c2d976"}, None):
            self.rows = rows
            self.assertIn("Session: 84c2d976,", self.message())

    def test_a_session_without_a_job_is_found_by_its_id(self):
        self.rows = {"name": "aic-named"}
        self.assertIn("Session: aic-named,", self.message(job=""))

    def test_it_holds_the_work_with_links_and_the_local_time(self):
        url = "https://github.com/owner/some-repo/"
        self.assertEqual(
            self.message().splitlines(),
            [
                "⏳ <b>Waiting for your input</b>",
                '📦 some-repo · <a href="%sissues/12">#12</a>' % url,
                '🔀 PR <a href="%spull/50">#50</a>: feat: one (#12)' % url,
                "🏁 Draft, checks passed",
                "❓ Waits for: a question",
                "💬 Session: 84c2d976, since 10:33 IST",
            ],
        )

    def test_a_title_is_escaped(self):
        self.prs = [dict(PR, title="a <b> & c")]
        self.assertIn("a &lt;b&gt; &amp; c", self.message())

    def test_after_the_worktree_the_branch_comes_from_the_transcript(self):
        self.branch = "master"
        path = self.home / "t.jsonl"
        path.write_text('{"gitBranch":"feat/11-old"}\n{"gitBranch":"fix/12-one"}\n{"gitBranch":"master"}\n')
        self.assertIn("#12</a>", self.message(transcript=str(path)))

    def test_without_a_pull_request_or_github(self):
        self.prs = []
        self.assertIn("No pull request yet", self.message())
        self.prs = None
        self.assertNotIn("🏁", self.message())

    def test_the_result(self):
        for changes, words in (
            ({"state": "MERGED"}, "Merged"),
            ({"state": "CLOSED"}, "Closed without a merge"),
            ({"isDraft": False}, "Ready, checks passed"),
            ({"statusCheckRollup": [{"conclusion": "FAILURE"}, {"conclusion": ""}]}, "Draft, checks failed"),
            ({"statusCheckRollup": [{"conclusion": ""}]}, "Draft, checks not finished"),
            ({"statusCheckRollup": []}, "Draft, checks not finished"),
            ({"statusCheckRollup": [{"state": "SUCCESS"}]}, "Draft, checks passed"),
        ):
            self.assertEqual(wait_alert.result(dict(PR, **changes)), words)

    def test_a_sample_of_each_kind(self):
        self.assertEqual(wait_alert.main(["--samples"]), 0)
        self.assertEqual(len(self.sent), len(wait_alert.notify.KINDS))


class ReloadTest(Case):
    def test_changed_code_starts_a_new_watcher_before_the_next_message(self):
        self.stop()
        stamps = iter(["old", "old"])
        with mock.patch.object(wait_alert, "code_stamp", lambda: next(stamps, "new")):
            self.watch()
        self.assertEqual(self.sent, [])
        self.assertEqual(self.processes, [["--watch"]])
        self.assertEqual(len(wait_alert.read_waits()), 1)
        with wait_alert.take_lock() as lock:  # free for the new watcher
            self.assertIsNotNone(lock)

    def test_the_stamp_changes_with_the_script_and_with_a_library(self):
        folder = self.home / "scripts"
        (folder / "lib").mkdir(parents=True)
        files = [folder / "wait-alert.py", folder / "lib" / "notify.py"]
        for path in files:
            path.write_text("")
        with mock.patch.object(wait_alert, "__file__", str(files[0])):
            for path in files:
                before = wait_alert.code_stamp()
                os.utime(str(path), (1, 1))
                self.assertNotEqual(wait_alert.code_stamp(), before, path.name)


class WorkerTest(Case):
    def test_a_stop_records_the_session_of_the_branch(self):
        self.stop()
        self.rows = {"name": "aic-worker"}
        line = wait_alert.worker_line("owner/some-repo", "feat/12-one")
        self.assertEqual(line, "💬 Session: aic-worker")

    def test_an_unknown_branch_has_no_line(self):
        self.assertEqual(wait_alert.worker_line("owner/some-repo", "feat/99-none"), "")

    def test_the_running_session_has_its_own_line(self):
        self.rows = {"name": "aic-own"}
        with mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=SESSION):
            self.assertEqual(wait_alert.own_line(), "💬 Session: aic-own")
        with mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=""):
            self.assertEqual(wait_alert.own_line(), "")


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
