import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("wait_report", ROOT / "scripts" / "wait-report.py")
wait_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wait_report)


class WaitReportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.rows, self.count = [], 0

    def row(self, kind, minute, content, day="2026-12-30", cwd="/home/me/app", **more):
        self.count += 1
        stamp = "%sT%02d:%02d:00.000Z" % (day, 6 + minute // 60, minute % 60)
        row = dict(type=kind, uuid=str(self.count), timestamp=stamp, cwd=cwd, message={"content": content})
        self.rows.append(dict(row, **more))

    def owner(self, minute, **more):
        self.row("user", minute, "text", origin={"kind": "human"}, **more)

    def agent(self, minute, text="Done.", **more):
        self.row("assistant", minute, [{"type": "text", "text": text}], **more)

    def dialog(self, start, end, name="AskUserQuestion"):
        self.row("assistant", start, [{"type": "tool_use", "id": "d%d" % start, "name": name, "input": {}}])
        self.row("user", end, [{"type": "tool_result", "tool_use_id": "d%d" % start}])

    def report(self, *args, name="s", project="p"):
        path = self.folder / project / (name + ".jsonl")
        path.parent.mkdir(exist_ok=True)
        path.write_text("not json\n" + "".join(json.dumps(row) + "\n" for row in self.rows))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = wait_report.main([str(self.folder), "--until", "2026-12-30", "--json", *args])
        self.assertEqual(code, 0)
        return json.loads(out.getvalue())

    def as_minutes(self, report):
        by = report["by"]
        return {row[by]: (row["waits"], row["wait"] / 60, row["work"] / 60) for row in report["rows"]}

    def test_wait_and_work_between_two_messages(self):
        self.owner(0)
        self.agent(1, "Working")
        self.agent(5, "I pushed it. Merge the PR: gh pr merge 5 --squash")
        self.owner(25)
        self.assertEqual(self.as_minutes(self.report()), {"Merge a PR and clean up": (1, 20, 5)})

    def test_a_dialog_counts_as_wait_and_not_as_work(self):
        self.owner(0)
        self.dialog(2, 12)
        self.dialog(13, 16, "ExitPlanMode")
        self.agent(20)
        self.owner(21)
        self.assertEqual(
            self.as_minutes(self.report()),
            {"Question dialog": (1, 10, 0), "Plan dialog": (1, 3, 0), "Nothing asked": (1, 1, 7)},
        )

    def test_the_step_comes_from_the_end_of_the_last_answer(self):
        for text, step in (
            ("Shall I commit this?", "Allow a commit or a push"),
            ("The spec is ready. Go ahead?", "Approve a spec or a plan"),
            ("Run this:\n```sh\nls\n```", "Run a command"),
            ("Red or blue?", "Question in the text"),
            ("All tests pass.", "Nothing asked"),
            ("Go ahead?" + "x" * 2000, "Nothing asked"),
        ):
            self.assertEqual(wait_report.step_of(text), step)

    def test_4_hours_or_more_is_left_out_and_counted(self):
        self.owner(0)
        self.agent(1)
        self.owner(241)
        report = self.report()
        self.assertEqual(self.as_minutes(report), {"Nothing asked": (0, 0, 1)})
        self.assertEqual(report["left_out"], 1)

    def test_a_queued_message_has_no_wait(self):
        self.owner(0)
        self.agent(5)
        self.owner(6, promptSource="queued")
        self.assertEqual(self.as_minutes(self.report()), {"Nothing asked": (0, 0, 5)})

    def test_other_messages_are_not_the_owner(self):
        self.owner(0)
        self.agent(1)
        self.row("user", 3, "task done", origin={"kind": "task-notification"})
        self.agent(4)
        self.agent(5, isSidechain=True)
        self.owner(6)
        self.assertEqual(self.as_minutes(self.report()), {"Nothing asked": (1, 2, 4)})

    def test_a_copied_row_counts_once(self):
        self.owner(0)
        self.agent(1)
        self.owner(3)
        self.report(name="a")
        self.assertEqual(self.report(name="b")["sum"]["waits"], 1)

    def test_by_repo_and_by_week_in_the_window(self):
        tree = "/home/me/app/.claude/worktrees/x"
        for day in ("2026-12-01", "2026-12-20", "2026-12-30"):
            self.owner(0, day=day, cwd=tree)
            self.agent(1, day=day, cwd=tree)
            self.owner(2, day=day, cwd=tree)
        self.assertEqual(list(self.as_minutes(self.report("--by", "repo"))), ["app"])
        self.assertEqual(list(self.as_minutes(self.report("--by", "week"))), ["2026-12-14", "2026-12-28"])

    def test_the_table(self):
        self.owner(0)
        self.agent(15)
        self.owner(60)
        report = self.report()
        lines = wait_report.as_text(report).splitlines()
        self.assertEqual(lines[2].split(), "Nothing asked 1 0.8 h 0.2 h 1.0 h 75%".split())
        self.assertTrue(lines[3].startswith("Sum"))

    def test_a_missing_folder_is_an_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(wait_report.main(["/no/such/folder"]), 2)


if __name__ == "__main__":
    unittest.main()
