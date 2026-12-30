import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import autonomy  # noqa: E402

GREEN = [
    {
        "__typename": "CheckRun",
        "workflowName": name,
        "name": "x",
        "status": "COMPLETED",
        "conclusion": "SUCCESS",
    }
    for name in ("CI", "Commit format", "Security", "pre-commit")
]


def check(**changes):
    return dict(GREEN[0], **changes)


class IssuesTest(unittest.TestCase):
    def test_issues_come_from_the_branch_and_the_commits(self):
        self.assertEqual(autonomy.issue_numbers("feat/12-x", ["feat: a (#12)", "fix: b (#30)"]), [12, 30])
        self.assertEqual(autonomy.issue_numbers("main", ["feat: a"]), [])

    def test_an_epic_covers_itself_and_the_issues_that_start_a_task(self):
        epic = {"number": 7, "body": "- [ ] #12 One\n- [x] #13 Two\n- [ ] Usage log (#14)\n\nRelated: #15"}
        self.assertTrue(autonomy.covers(epic, [7]))
        self.assertTrue(autonomy.covers(epic, [12, 13, 7]))
        for numbers in ([14], [15], [12, 99], []):
            self.assertFalse(autonomy.covers(epic, numbers), numbers)


class ChecksTest(unittest.TestCase):
    def test_green_and_skipped_checks_pass(self):
        self.assertIsNone(autonomy.check_problem(GREEN + [check(conclusion="SKIPPED")]))

    def test_the_failed_open_pr_workflow_does_not_count(self):
        self.assertIsNone(
            autonomy.check_problem(GREEN + [check(workflowName="Open PR", conclusion="FAILURE")])
        )

    def test_a_failed_or_running_check_stops_the_merge(self):
        for bad in (check(conclusion="FAILURE"), check(conclusion="CANCELLED"), check(status="IN_PROGRESS")):
            self.assertIsNotNone(autonomy.check_problem(GREEN + [bad]))
        self.assertIsNotNone(
            autonomy.check_problem(GREEN + [{"__typename": "StatusContext", "state": "PENDING"}])
        )

    def test_a_missing_or_only_skipped_workflow_stops_the_merge(self):
        self.assertIn("CI", autonomy.check_problem(GREEN[1:]))
        self.assertIn("CI", autonomy.check_problem(GREEN[1:] + [check(conclusion="SKIPPED")]))
        self.assertIsNotNone(autonomy.check_problem([]))


class OwnerFilesTest(unittest.TestCase):
    def waits(self, path, **more):
        return bool(autonomy.owner_files([dict(filename=path, **more)]))

    def test_rule_files_wait_for_the_owner(self):
        for path in (
            ".github/workflows/ci.yml",
            ".claude/settings.json",
            "rules/gh-workflow.md",
            "standards/guardrails.json",
            "standards/autonomous.json",
            "skills/x/SKILL.md",
            "scripts/guard.py",
            "scripts/approved-pr.py",
            "scripts/lib/approval.py",
            "docs/specs/self-improving-loop.md",
            "tests/conftest.py",
            "AGENTS.md",
            "ai-coding.json",
            "pyproject.toml",
        ):
            self.assertTrue(self.waits(path), path)

    def test_docs_tests_and_other_scripts_do_not_wait(self):
        for path in (
            "docs/user/start.md",
            "tests/test_new.py",
            "scripts/model-usage.py",
            "scripts/new-tool.py",
        ):
            self.assertFalse(self.waits(path), path)

    def test_a_rule_file_that_is_moved_away_waits(self):
        self.assertTrue(self.waits("docs/old.py", previous_filename="scripts/guard.py"))

    def test_every_script_that_a_hook_runs_waits(self):
        text = (ROOT / "standards" / "claude-settings.json").read_text()
        todo, seen = set(re.findall(r"scripts/([\w-]+\.(?:py|sh))", text)), set()
        self.assertIn("guard.py", todo)
        while todo:
            name = todo.pop()
            seen.add(name)
            source = (ROOT / "scripts" / name).read_text()
            called = set(re.findall(r'"([\w-]+\.(?:py|sh))"', source))
            todo |= {other for other in called if (ROOT / "scripts" / other).is_file()} - seen
        for name in sorted(seen):
            self.assertTrue(self.waits("scripts/" + name), name)

    def test_the_list_is_valid_json_with_a_reason(self):
        config = json.loads((ROOT / "standards" / "autonomous.json").read_text())
        self.assertTrue(config["_doc"])


if __name__ == "__main__":
    unittest.main()
