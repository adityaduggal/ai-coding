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
spec = importlib.util.spec_from_file_location("approved_pr", ROOT / "scripts" / "approved-pr.py")
approved_pr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(approved_pr)
OWNER = {"login": "adityaduggal"}
SHA = "a" * 40


class FakeGitHub:
    """Answers gh calls, and records the ones that write."""

    def __init__(self):
        self.flag = {"autonomous": True}
        self.epics = [
            {
                "number": 7,
                "title": "Epic",
                "state": "OPEN",
                "body": "- [ ] #12 One",
                "author": OWNER,
                "labels": {"nodes": [{"name": "type:epic"}, {"name": "approved"}]},
                "userContentEdits": {"totalCount": 0, "nodes": []},
            }
        ]
        self.pr = {
            "number": 50,
            "title": "feat: one (#12)",
            "state": "OPEN",
            "isDraft": True,
            "baseRefName": "master",
            "headRefName": "feat/12-one",
            "headRefOid": SHA,
            "isCrossRepository": False,
            "mergeable": "MERGEABLE",
            "changedFiles": 1,
            "commits": [{"messageHeadline": "feat: one (#12)"}],
            "closingIssuesReferences": [],
            "statusCheckRollup": [
                {"workflowName": name, "name": "x", "status": "COMPLETED", "conclusion": "SUCCESS"}
                for name in ("CI", "Commit format", "Security", "pre-commit")
            ],
        }
        self.files = [{"filename": "docs/user/one.md"}]
        self.open_prs = []
        self.writes = []
        self.merge_fails = False

    def __call__(self, *args):
        text = " ".join(args)
        if "graphql" in text:
            return json.dumps({"data": {"repository": {"issues": {"nodes": self.epics}}}})
        if "/events" in text:
            event = {"event": "labeled", "created_at": "2026-12-30T10:00:00Z", "actor": OWNER}
            return json.dumps([[dict(event, label={"name": "approved"}, performed_via_github_app=None)]])
        if "contents/ai-coding.json" in text:
            return json.dumps(self.flag)
        if "/files" in text:
            return json.dumps([self.files])
        if args[:2] == ("pr", "view"):
            return json.dumps(self.pr)
        if args[:2] == ("pr", "list"):
            return json.dumps(self.open_prs)
        self.writes.append(args)
        if args[:2] == ("pr", "merge") and self.merge_fails:
            raise subprocess.CalledProcessError(1, "gh", stderr="not mergeable")
        return "https://github.com/adityaduggal/ai-coding/pull/50\n"

    def verbs(self):
        return [" ".join(args[:2]) for args in self.writes]


class Case(unittest.TestCase):
    def setUp(self):
        self.github = FakeGitHub()
        self.usage = None
        for target, name, value in (
            (approved_pr.approval, "gh", self.github),
            (approved_pr, "usage_problem", lambda: self.usage),
            (approved_pr.notify, "send", lambda text: True),
            (approved_pr.notify, "alert", lambda *args: True),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_script(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = approved_pr.main(list(argv))
        return code, out.getvalue() + err.getvalue()

    def assert_refused(self, words, *argv):
        code, text = self.run_script(*(argv or ("merge", "50")))
        self.assertEqual(code, 1, text)
        self.assertIn(words, text)
        self.assertEqual(self.github.writes, [])


class MergeTest(Case):
    def test_an_approved_green_pr_is_merged_at_the_checked_commit(self):
        code, text = self.run_script("merge", "50")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.github.verbs(), ["pr ready", "pr merge", "issue comment", "issue comment"])
        merge = self.github.writes[1]
        self.assertIn("--squash", merge)
        self.assertEqual(merge[merge.index("--match-head-commit") + 1], SHA)
        self.assertEqual([args[2] for args in self.github.writes[2:]], ["12", "7"])

    def test_check_only_changes_nothing(self):
        code, text = self.run_script("merge", "50", "--check")
        self.assertEqual((code, self.github.writes), (0, []), text)
        self.assertIn("may merge", text)

    def test_without_the_flag_on_master_nothing_happens(self):
        for flag in ({}, {"autonomous": False}, {"autonomous": "true"}):
            self.github.flag = flag
            self.assert_refused("autonomous")

    def test_an_epic_that_is_not_approved_is_refused(self):
        self.github.epics[0]["author"] = {"login": "someone-else"}
        self.assert_refused("someone-else")
        self.github.epics = []
        self.assert_refused("no approved epic")

    def test_an_issue_outside_the_epic_is_refused(self):
        self.github.pr["commits"].append({"messageHeadline": "fix: other (#99)"})
        self.assert_refused("#99")

    def test_an_issue_that_the_pr_would_close_counts_too(self):
        self.github.pr["closingIssuesReferences"] = [{"number": 98}]
        self.assert_refused("#98")

    def test_a_rule_file_waits_for_the_owner(self):
        self.github.files = [{"filename": "scripts/guard.py"}]
        self.assert_refused("scripts/guard.py")

    def test_a_file_list_that_is_not_complete_is_refused(self):
        self.github.pr["changedFiles"] = 2
        self.assert_refused("file list")

    def test_the_state_of_the_pr_is_checked(self):
        for key, value in (
            ("state", "MERGED"),
            ("baseRefName", "other"),
            ("isCrossRepository", True),
            ("mergeable", "CONFLICTING"),
        ):
            before = self.github.pr[key]
            self.github.pr[key] = value
            self.assert_refused("PR #50")
            self.github.pr[key] = before

    def test_red_ci_is_refused(self):
        self.github.pr["statusCheckRollup"][0]["conclusion"] = "FAILURE"
        self.assert_refused("CI")

    def test_the_limits_are_checked(self):
        self.usage = "start: no (weekly)"
        self.assert_refused("weekly")

    def test_a_failed_merge_makes_the_pr_a_draft_again(self):
        self.github.merge_fails = True
        code, text = self.run_script("merge", "50")
        self.assertEqual(code, 2)
        self.assertIn("not mergeable", text)
        self.assertEqual(self.github.verbs(), ["pr ready", "pr merge", "pr ready"])
        self.assertIn("--undo", self.github.writes[-1])

    def test_a_wrong_command_is_an_error(self):
        for argv in ((), ("merge",), ("merge", "x"), ("delete", "5")):
            with self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()):
                approved_pr.main(list(argv))
            self.assertEqual(stop.exception.code, 2)


class OpenTest(Case):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.remote, self.repo, self.body = (
            base / "adityaduggal" / "ai-coding.git",
            base / "w",
            base / "body.md",
        )
        self.body.write_text("Part of #12\n")
        self.remote.mkdir(parents=True)
        self.git("init", "-q", "--bare", str(self.remote), cwd=base)
        self.git("init", "-q", str(self.repo), cwd=base)
        for key, value in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
            self.git("config", key, value)
        self.git("checkout", "-q", "-b", "master")
        self.git("commit", "-q", "--allow-empty", "--no-verify", "-m", "start")
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "-q", "origin", "master")
        self.git("checkout", "-q", "-b", "feat/12-one")
        self.git("commit", "-q", "--allow-empty", "--no-verify", "-m", "feat: one (#12)")
        before = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, before)

    def git(self, *args, cwd=None):
        done = subprocess.run(["git", *args], cwd=str(cwd or self.repo), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def pushed(self):
        return self.git("branch", "--list", "feat/12-one", cwd=self.remote)

    def open(self):
        return self.run_script("open", "--body-file", str(self.body))

    def test_it_pushes_and_opens_a_draft(self):
        code, text = self.open()
        self.assertEqual(code, 0, text)
        self.assertTrue(self.pushed())
        self.assertEqual(self.github.verbs(), ["pr create"])
        create = self.github.writes[0]
        self.assertIn("--draft", create)
        self.assertEqual(create[create.index("--title") + 1], "feat: one (#12)")

    def test_with_an_open_pr_it_only_pushes(self):
        self.github.open_prs = [{"number": 50}]
        code, text = self.open()
        self.assertEqual((code, self.github.writes), (0, []), text)
        self.assertTrue(self.pushed())

    def test_refused_work_is_not_pushed(self):
        self.github.epics = []
        self.assertEqual(self.open()[0], 1)
        self.assertFalse(self.pushed())

    def test_a_protected_branch_or_open_changes_are_refused(self):
        (self.repo / "new.txt").write_text("x")
        self.assertIn("not committed", self.open()[1])
        (self.repo / "new.txt").unlink()
        self.git("checkout", "-q", "master")
        self.assertEqual(self.open()[0], 1)
        self.assertEqual(self.github.writes, [])

    def test_another_repo_is_refused(self):
        self.git("remote", "set-url", "origin", "git@github.com:adityaduggal/rigpl-erpnext.git")
        code, text = self.open()
        self.assertEqual(code, 1)
        self.assertIn("only works in adityaduggal/ai-coding", text)

    def test_a_body_with_a_secret_is_refused(self):
        with mock.patch.object(approved_pr.guard, "check_no_pii", return_value=True):
            code, text = self.open()
        self.assertEqual(code, 1)
        self.assertIn("secret", text)
        self.assertFalse(self.pushed())


if __name__ == "__main__":
    unittest.main()
