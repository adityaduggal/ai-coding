import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "lib"))
import runstats  # noqa: E402


def row(minute, kind="assistant", **more):
    return dict(type=kind, timestamp="2026-12-30T08:%02d:00.000Z" % minute, **more)


def owner(minute):
    return row(minute, "user", origin={"kind": "human"})


class RunStatsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.transcript = Path(tmp.name) / "session.jsonl"

    def write(self, path, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(each) + "\n" for each in rows) + "not json\n")

    def test_the_time_that_you_wait_is_not_work(self):
        queued = row(30, "attachment", attachment={"type": "queued_command", "origin": {"kind": "human"}})
        notification = row(32, "user", origin={"kind": "task-notification"})
        rows = [owner(0), row(5), owner(20), row(25), queued, notification, row(42)]
        self.assertEqual(runstats.run_times(rows), (42 * 60, 22 * 60, 12 * 60))
        self.assertIsNone(runstats.run_times([row(1)]))

    def test_the_time_at_an_open_question_is_not_work(self):
        call = {"type": "tool_use", "id": "q", "name": "AskUserQuestion"}
        reply = {"type": "tool_result", "tool_use_id": "q"}
        rows = [
            owner(0),
            row(5, message={"content": [call]}),
            row(50, "user", message={"content": [reply]}),
            row(51),
        ]
        self.assertEqual(runstats.run_times(rows), (51 * 60, 6 * 60, 60))

    def test_the_lines_of_the_message(self):
        self.write(self.transcript, [owner(0), row(59)])
        folder = self.transcript.with_suffix("") / "subagents"
        self.write(folder / "agent-a.jsonl", [row(1), row(13)])
        (folder / "agent-a.meta.json").write_text('{"agentType": "builder"}')
        start = {"five_hour": [25, 100], "seven_day": [11, 200]}
        now = {"five_hour": [31, 100], "seven_day": [12, 999]}
        self.assertEqual(
            runstats.facts(str(self.transcript), start, now),
            [
                "⏱ Total 59 min, AI worked 59 min",
                "🚶 Without you, since your last message: 59 min",
                "🤖 Agents: 1 (builder 12 min)",
                "📊 5-hour limit 31% (+6), week 12%, all sessions together",
            ],
        )

    def test_what_cannot_be_read_is_left_out(self):
        self.assertEqual(runstats.facts(str(self.transcript), None, None), [])
        self.assertEqual(runstats.duration(3900), "1 h 5 min")


if __name__ == "__main__":
    unittest.main()
