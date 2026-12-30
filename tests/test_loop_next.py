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
spec = importlib.util.spec_from_file_location("loop_next", ROOT / "scripts" / "loop-next.py")
loop_next = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loop_next)

ISSUE = {"number": 12, "title": "One"}
FAKE_CLAUDE = """#!/bin/sh
if [ "$1" = agents ]; then cat "%(home)s/rows"; exit; fi
for arg in "$@"; do printf '%%s\\n' "$arg" >> "%(home)s/started"; done
count=$(grep -c -- --bg "%(home)s/started")
echo "backgrounded · 0000000$count · aic-12-next-$count"
echo "  claude attach 0000000$count    open in this terminal"
"""


class LoopNextTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        fake = self.home / "claude"
        fake.write_text(FAKE_CLAUDE % {"home": self.home})
        fake.chmod(0o755)
        self.rows([])
        self.flag, self.refusal, self.usage, self.approved_at = True, None, None, "2026-12-30T10:00:00Z"
        self.issues = [ISSUE]
        self.told = []
        path = "%s:%s" % (self.home, os.environ["PATH"])
        for patcher in (
            mock.patch.dict(os.environ, HOME=str(self.home), PATH=path, CLAUDE_JOB_DIR=""),
            mock.patch.object(loop_next.approval, "autonomous", lambda: self.flag),
            mock.patch.object(loop_next.approval, "candidates", lambda: self.issues),
            mock.patch.object(loop_next.approval, "events", lambda number: []),
            mock.patch.object(loop_next.approval, "refusal", lambda issue, history: self.refusal),
            mock.patch.object(loop_next.approval, "approved_at", lambda history: self.approved_at),
            mock.patch.object(loop_next, "usage_problem", lambda: self.usage),
            mock.patch.object(loop_next.notify, "tell_owner", self.told.append),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def rows(self, rows):
        (self.home / "rows").write_text(json.dumps(rows))

    def started(self):
        path = self.home / "started"
        return path.read_text().splitlines() if path.exists() else []

    def run_script(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return loop_next.main(list(argv) or ["12"])

    def run_in(self, session):
        """Run it inside the background session with this id."""
        with mock.patch.dict(os.environ, CLAUDE_JOB_DIR="/x/jobs/" + session):
            return self.run_script()

    def merge_in(self, session):
        with mock.patch.dict(os.environ, CLAUDE_JOB_DIR="/x/jobs/" + session):
            loop_next.record_merge(12)

    def assert_refused(self, words):
        before = self.started()
        self.assertEqual(self.run_script(), 1)
        self.assertIn(words, self.told[-1])
        self.assertEqual(self.started(), before)

    def test_it_starts_a_session_in_the_background(self):
        self.assertEqual(self.run_script(), 0)
        words = self.started()
        self.assertEqual(words[:5], ["--bg", "--name", "aic-12-next-1", "--permission-mode", "auto"])
        self.assertEqual(words[5], "--model")
        self.assertIn("sonnet", words[6])
        self.assertIn("#12", words[7])
        self.assertEqual(self.told, [])

    def test_it_refuses_without_the_flag_the_approval_or_room(self):
        self.flag = False
        self.assert_refused("autonomous")
        self.flag, self.refusal = True, "the text changed"
        self.assert_refused("the text changed")
        self.refusal, self.usage = None, "start: no (weekly)"
        self.assert_refused("weekly")
        self.usage, self.issues = None, []
        self.assert_refused("label approved")

    def test_the_stop_file_of_the_owner_stops_it(self):
        stop = self.home / ".config" / "aic-loop" / "stop"
        stop.parent.mkdir(parents=True)
        stop.touch()
        self.assert_refused("aic-loop/stop")

    def test_one_session_at_a_time(self):
        self.run_script()
        for state in ("working", "blocked"):
            self.rows([{"id": "00000001", "state": state}])
            self.assert_refused("00000001")
        self.rows([{"id": "00000001", "state": "done"}, {"id": "ffffffff", "state": "working"}])
        self.assertEqual(self.run_script(), 0)

    def test_the_session_that_asks_does_not_count_as_running(self):
        self.run_script()
        self.rows([{"id": "00000001", "state": "working"}])
        self.assertEqual(self.run_in("00000001"), 0)

    def test_a_new_approval_does_not_hide_a_running_session(self):
        self.run_script()
        self.rows([{"id": "00000001", "state": "working"}])
        self.approved_at = "2026-12-31T10:00:00Z"
        self.assert_refused("00000001")

    def test_a_session_without_a_known_id_is_found_by_its_name(self):
        self.rows([{"id": "abcdef12", "name": "aic-12-next-1", "state": "working"}])
        self.assert_refused("abcdef12")

    def test_it_stops_after_2_sessions_without_a_merge(self):
        self.run_script()
        self.run_script()
        self.assert_refused("without a merge")
        self.merge_in("00000002")
        self.assertEqual(self.run_script(), 0)

    def test_it_stops_after_5_sessions(self):
        for number in range(1, 6):
            self.assertEqual(self.run_script(), 0)
            self.merge_in("0000000%d" % number)
        self.assert_refused("5 sessions")
        self.approved_at = "2026-12-31T10:00:00Z"  # approved again
        self.assertEqual(self.run_script(), 0)

    def test_a_damaged_state_does_not_reset_the_limits(self):
        self.run_script()
        before = self.started()
        (self.home / ".local/state/aic-loop/next.json").write_text("{")
        self.assertEqual(self.run_script(), 2)
        self.assertEqual(self.started(), before)
        self.assertIn("stopped", self.told[-1])

    def test_a_start_without_an_answer_counts(self):
        (self.home / "claude").write_text("#!/bin/sh\n[ \"$1\" = agents ] && echo '[]' && exit\nexit 1\n")
        self.assertEqual([self.run_script(), self.run_script()], [2, 2])
        self.assert_refused("without a merge")

    def test_a_wrong_command_is_an_error(self):
        for argv in (("x",), ("1", "2")):
            self.assertEqual(self.run_script(*argv), 2)
        self.assertEqual(self.told, [])

    def test_the_state_keeps_the_last_20_issues(self):
        with loop_next.locked_state() as state:
            for number in range(30):
                state.issue(number, "x")
            state.save()
        kept = json.loads((self.home / ".local/state/aic-loop/next.json").read_text())
        self.assertEqual(sorted(map(int, kept)), list(range(10, 30)))

    def test_it_runs_as_a_command(self):
        done = subprocess.run(["python3", str(ROOT / "scripts" / "loop-next.py")], capture_output=True)
        self.assertEqual(done.returncode, 2)


if __name__ == "__main__":
    unittest.main()
