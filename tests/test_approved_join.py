import contextlib
import importlib.util
import io
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("approved_join", ROOT / "scripts" / "approved-join.py")
approved_join = importlib.util.module_from_spec(spec)
spec.loader.exec_module(approved_join)


def issue(number, priority="P1", body="Text", epic=False):
    labels = ["approved", "priority:" + priority] + (["type:epic"] if epic else [])
    return {
        "number": number,
        "title": "Issue %d" % number,
        "state": "OPEN",
        "body": body,
        "author": {"login": "adityaduggal"},
        "labels": {"nodes": [{"name": name} for name in labels]},
        "userContentEdits": {"totalCount": 0, "nodes": []},
    }


class JoinTest(unittest.TestCase):
    def setUp(self):
        self.issues = [issue(12), issue(13, "P0"), issue(14, "P2")]
        self.open = {}  # number: the open issue that is not approved by its own label
        self.branch, self.subjects, self.numstat = "feat/11-a", ["feat: a (#11)"], "10\t5\ta.py"
        for target, name, value in (
            (approved_join.approval, "candidates", lambda: self.issues),
            (approved_join.approval, "events", lambda number: []),
            (approved_join.approval, "refusal", lambda found, history: None),
            (approved_join, "open_issue", self.open.get),
            (approved_join, "git", self.git),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def git(self, *args):
        if args[0] == "log":
            return "\n".join(self.subjects)
        return self.numstat if args[0] == "diff" else self.branch

    def run_script(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = approved_join.main([])
        return code, out.getvalue()

    def listed(self):
        return [int(line.split()[0][1:]) for line in self.run_script()[1].splitlines() if line[:1] == "#"]

    def test_the_highest_priority_is_first_then_the_lowest_number(self):
        self.issues.append(issue(10, "P1"))
        self.assertEqual(self.listed(), [13, 10, 12, 14])

    def test_an_issue_of_this_pull_request_is_not_listed(self):
        self.subjects.append("fix: b (#12)")
        self.assertEqual(self.listed(), [13, 14])

    def test_an_open_dependency_holds_an_issue_back(self):
        self.issues[0]["body"] = "Depends on: #99"
        self.open[99] = issue(99)
        self.assertEqual(self.listed(), [13, 14])
        self.subjects.append("fix: b (#99)")  # done on this branch
        self.assertEqual(self.listed(), [13, 12, 14])

    def test_the_open_tasks_of_an_approved_epic_are_listed_and_not_the_epic(self):
        self.issues = [issue(7, epic=True, body="- [ ] #20 A\n- [x] #21 B\n- [ ] #22 C")]
        self.open[20] = issue(20)
        self.assertEqual(self.listed(), [20])

    def test_a_full_pull_request_takes_no_more(self):
        for subjects, numstat in (
            (["(#1)", "(#2)", "(#11)"], "1\t1\ta"),
            (["(#11)"], "300\t101\ta\n-\t-\timage.png"),
        ):
            self.subjects, self.numstat = subjects, numstat
            code, text = self.run_script()
            self.assertEqual((code, self.listed()), (1, []), text)
            self.assertIn("full", text)

    def test_with_nothing_to_join_the_owner_is_asked(self):
        self.issues = []
        code, text = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn("approve", text)


if __name__ == "__main__":
    unittest.main()
