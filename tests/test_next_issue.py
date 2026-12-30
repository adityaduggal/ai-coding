import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "next-issue.py"
spec = importlib.util.spec_from_file_location("next_issue", SCRIPT)
next_issue = importlib.util.module_from_spec(spec)
spec.loader.exec_module(next_issue)


def issue(number, labels=("priority:P2",), title="t", body=""):
    return {
        "number": number,
        "title": title,
        "labels": [{"name": n} for n in labels],
        "body": body,
        "url": "https://github.com/o/r/issues/%d" % number,
    }


def order(issues, closed=()):
    return [i["number"] for i in next_issue.rank(issues, set(closed))]


class RankTest(unittest.TestCase):
    def test_blocked_until_the_dependency_is_closed(self):
        issues = [issue(1, body="Depends on #2"), issue(2), issue(3, body="Depends on: #99")]
        self.assertEqual(order(issues), [2, 3])
        self.assertEqual(order(issues, closed=[2]), [1, 3])

    def test_a_dependency_in_a_code_block_does_not_block(self):
        self.assertEqual(order([issue(1, body="```\nDepends on #2\n```"), issue(2)]), [1, 2])

    def test_later_and_epics_are_left_out(self):
        issues = [issue(1, title="Later: x"), issue(2, ["type:epic", "priority:P0"]), issue(3)]
        self.assertEqual(order(issues), [3])

    def test_priority_labels_order_the_list(self):
        issues = [issue(n, ["priority:P%d" % (4 - n)]) for n in (1, 2, 3, 4)]
        self.assertEqual(order(issues), [4, 3, 2, 1])

    def test_no_label_counts_as_p2(self):
        issues = [issue(1, ["priority:P3"]), issue(2, []), issue(3, ["priority:P1"])]
        self.assertEqual(order(issues), [3, 2, 1])

    def test_bug_first_within_one_priority(self):
        issues = [issue(1), issue(2, ["priority:P2", "type:bug"]), issue(3, ["priority:P1"])]
        self.assertEqual(order(issues), [3, 2, 1])

    def test_smaller_size_first_and_no_size_last(self):
        sizes = {1: None, 2: "L", 3: "M", 4: "S", 5: "XS"}
        issues = [issue(n, ["priority:P2"] + (["size:" + s] if s else [])) for n, s in sizes.items()]
        self.assertEqual(order(issues), [5, 4, 3, 2, 1])

    def test_same_epic_as_the_closed_issue_breaks_the_tie(self):
        epic = issue(9, ["type:epic"], body="- [x] #5 done\n- [ ] two (#3)\n\nSee #1.")
        issues = [epic, issue(1), issue(2), issue(3)]
        self.assertEqual(order(issues, closed=[5]), [3, 1, 2])
        self.assertEqual(order(issues), [1, 2, 3])


class OutputTest(unittest.TestCase):
    def test_top_3_with_the_session_command_and_the_unlabelled_note(self):
        text = "\n".join(next_issue.report([issue(n) for n in (4, 3, 2)] + [issue(1, [])]))
        self.assertIn("#1 priority:P2 (no priority label)", text)
        self.assertIn("#3 priority:P2", text)
        self.assertNotIn("#4 ", text)
        self.assertIn('claude "work on o/r#1"', text)

    def test_nothing_to_suggest(self):
        self.assertIn("none", "\n".join(next_issue.report([])))


class CliTest(unittest.TestCase):
    def run_script(self, body, code=0, *args):
        with tempfile.TemporaryDirectory() as tmp:
            gh = Path(tmp) / "gh"
            gh.write_text(
                "#!/usr/bin/env python3\nimport sys\nsys.stdout.write(%r)\nsys.exit(%d)\n" % (body, code)
            )
            gh.chmod(0o755)
            return subprocess.run(
                [sys.executable, str(SCRIPT), *args],
                capture_output=True,
                text=True,
                env=dict(os.environ, NEXT_ISSUE_GH=str(gh)),
                timeout=60,
            )

    def test_prints_the_list(self):
        result = self.run_script(json.dumps([issue(7)]), 0, "--repo", "o/r")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('claude "work on o/r#7"', result.stdout)

    def test_gh_failure_exits_2(self):
        self.assertEqual(self.run_script("", 1).returncode, 2)


if __name__ == "__main__":
    unittest.main()
