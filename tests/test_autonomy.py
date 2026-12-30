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


def labels(*names):
    return {"nodes": [{"name": name} for name in names]}


def check(**changes):
    return dict(GREEN[0], **changes)


class IssuesTest(unittest.TestCase):
    def test_issues_come_from_the_branch_and_the_commits(self):
        self.assertEqual(autonomy.issue_numbers("feat/12-x", ["feat: a (#12)", "fix: b (#30)"]), [12, 30])
        self.assertEqual(autonomy.issue_numbers("main", ["feat: a"]), [])

    def test_an_epic_covers_itself_and_the_issues_that_start_a_task(self):
        epic = {
            "number": 7,
            "labels": labels("type:epic", "approved"),
            "body": "- [ ] #12 One\n- [x] #13 Two\n- [ ] Usage log (#14)\n\nRelated: #15",
        }
        self.assertTrue(autonomy.covers(epic, [7]))
        self.assertTrue(autonomy.covers(epic, [12, 13, 7]))
        for numbers in ([14], [15], [12, 99], []):
            self.assertFalse(autonomy.covers(epic, numbers), numbers)

    def test_an_issue_that_is_no_epic_covers_only_itself(self):
        issue = {"number": 7, "labels": labels("approved"), "body": "- [ ] #12 One"}
        self.assertTrue(autonomy.covers(issue, [7]))
        self.assertFalse(autonomy.covers(issue, [7, 12]))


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
            "scripts/setup-telegram.py",
            "docs/specs/approved-issues.md",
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

    def allowed(self, line, *paths):
        names = autonomy.allowed_files("Text\n%s\nMore" % line)
        return [path for path in paths if not autonomy.owner_files([{"filename": path}], names)]

    def test_the_approved_issue_can_name_single_files(self):
        both = ("rules/logs.md", "AGENTS.md")
        self.assertEqual(self.allowed("Owner files: `rules/logs.md`, AGENTS.md", *both), list(both))
        self.assertEqual(self.allowed("Owner files: rules/logs.md", *both), ["rules/logs.md"])

    def test_a_wide_pattern_or_a_folder_allows_nothing(self):
        for entry in ("*", "rules/*", "rules/", "rules", "**/logs.md", "./rules/logs.md"):
            self.assertEqual(self.allowed("Owner files: " + entry, "rules/logs.md"), [], entry)

    def test_only_one_line_that_starts_with_the_words_counts(self):
        for line in (
            "Say `Owner files: rules/logs.md` here",
            "> Owner files: rules/logs.md",
            "Owner files: rules/logs.md\nOwner files: rules/logs.md",
            "",
        ):
            self.assertEqual(self.allowed(line, "rules/logs.md"), [], line)

    def test_a_line_that_the_owner_does_not_see_allows_nothing(self):
        line = "Owner files: rules/logs.md"
        for text in ("<!--\n%s\n-->", "<!--\n%s", "```\n%s\n```", "~~~text\r\n%s\r\n~~~", "```\n%s"):
            self.assertEqual(self.allowed(text % line, "rules/logs.md"), [], text)
        both = "```sh\nls\n```\n<!-- x -->\n" + line
        self.assertEqual(self.allowed(both, "rules/logs.md"), ["rules/logs.md"])

    def test_everything_that_the_deciding_scripts_import_always_waits(self):
        names = ("guard", "approved-pr", "loop-next", "loop-usage", "loop-approval", "worktree-check")
        todo, seen = {"scripts/%s.py" % name for name in (*names, "sync-settings")}, set()
        while todo:
            path = todo.pop()
            seen.add(path)
            source = (ROOT / path).read_text()
            for name in re.findall(r"^\s*(?:import|from) (\w+)", source, re.M):
                library = "scripts/lib/%s.py" % name
                if (ROOT / library).is_file() and library not in seen:
                    todo.add(library)
        self.assertIn("scripts/lib/notify.py", seen)
        for path in sorted(seen):
            self.assertEqual(self.allowed("Owner files: " + path, path), [], path)

    def test_the_files_that_decide_what_an_agent_may_do_always_wait(self):
        for path in (
            "standards/autonomous.json",
            "standards/guardrails.json",
            "standards/claude-settings.json",
            "ai-coding.json",
            "scripts/guard.py",
            "scripts/approved-pr.py",
            "scripts/loop-next.py",
            "scripts/loop-approval.py",
            "scripts/lib/approval.py",
            "scripts/lib/autonomy.py",
            "scripts/lib/ownerlabel.py",
            "scripts/lib/cleargate.py",
            ".github/workflows/ci.yml",
        ):
            self.assertTrue((ROOT / path).exists(), path)
            self.assertEqual(self.allowed("Owner files: " + path, path), [], path)

    def test_a_moved_file_needs_both_names(self):
        moved = [{"filename": "docs/logs.md", "previous_filename": "rules/logs.md"}]
        self.assertEqual(autonomy.owner_files(moved, {"docs/logs.md"}), ["rules/logs.md"])
        self.assertEqual(autonomy.owner_files(moved, {"rules/logs.md"}), [])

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
