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
        self.after, self.left = [], []
        for target, name, value in (
            (approved_pr.approval, "gh", self.github),
            (approved_pr.loop_next, "usage_problem", lambda: self.usage),
            (approved_pr, "clean_up", lambda pr: self.after.append("clean up") or self.left),
            (approved_pr.loop_next, "record_merge", lambda number: self.after.append("merged %d" % number)),
            (approved_pr.loop_next, "main", lambda argv: self.after.append("next %s" % argv[0])),
            (approved_pr.notify, "send", lambda text: True),
            (approved_pr.notify, "alert", lambda *args: True),
            (approved_pr.wait_alert, "own_line", lambda: "💬 Session: aic-worker"),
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
        self.assertEqual(self.after, ["clean up", "merged 7", "next 7"])

    def test_the_merged_message_names_the_session(self):
        with mock.patch.object(approved_pr.notify, "tell_owner") as told:
            self.run_script("merge", "50")
        self.assertIn("💬 Session: aic-worker", told.call_args[0][2])

    def test_an_approved_issue_that_is_no_epic_merges_and_closes(self):
        self.github.epics[0].update(number=12, body="Text", labels={"nodes": [{"name": "approved"}]})
        self.github.pr["closingIssuesReferences"] = [{"number": 12}]
        code, text = self.run_script("merge", "50")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.github.verbs(), ["pr ready", "pr merge", "issue comment"])
        self.assertEqual(self.after, ["clean up", "merged 12"])

    def test_with_something_left_to_clean_up_no_session_starts(self):
        self.left = ["the worktree stays"]
        code, text = self.run_script("merge", "50")
        self.assertEqual((code, self.after), (0, ["clean up", "merged 7"]))
        self.assertIn("clean up first: the worktree stays", text)

    def test_check_only_changes_nothing(self):
        code, text = self.run_script("merge", "50", "--check")
        self.assertEqual((code, self.github.writes), (0, []), text)
        self.assertIn("may merge", text)
        self.assertEqual(self.after, [])

    def test_without_the_flag_on_master_nothing_happens(self):
        for flag in ({}, {"autonomous": False}, {"autonomous": "true"}):
            self.github.flag = flag
            self.assert_refused("autonomous")

    def test_an_epic_that_is_not_approved_is_refused(self):
        self.github.epics[0]["author"] = {"login": "someone-else"}
        self.assert_refused("someone-else")
        self.github.epics = []
        self.assert_refused("no approved issue")

    def test_an_issue_outside_the_epic_is_refused(self):
        self.github.pr["commits"].append({"messageHeadline": "fix: other (#99)"})
        self.assert_refused("#99")

    def test_an_issue_that_the_pr_would_close_counts_too(self):
        self.github.pr["closingIssuesReferences"] = [{"number": 98}]
        self.assert_refused("#98")

    def test_a_rule_file_waits_for_the_owner(self):
        self.github.files = [{"filename": "scripts/guard.py"}]
        self.assert_refused("scripts/guard.py")

    def test_a_pull_request_that_waits_sends_its_link(self):
        self.github.files = [{"filename": "scripts/guard.py"}]
        with mock.patch.object(approved_pr.notify, "waits_for_owner") as waits:
            self.run_script("merge", "50")
        waits.assert_called_once_with(approved_pr.SLUG, 50)

    def test_a_file_that_the_approved_issue_names_may_change(self):
        self.github.epics[0]["body"] += "\r\n\r\nOwner files: `rules/logs.md`, scripts/guard.py\r\n"
        self.github.files = [{"filename": "rules/logs.md"}]
        self.assertEqual(self.run_script("merge", "50", "--check")[0], 0)
        self.github.files = [{"filename": "scripts/guard.py"}]
        self.assert_refused("scripts/guard.py")

    def test_a_task_that_is_approved_besides_its_epic_brings_its_files(self):
        task = dict(self.github.epics[0], number=12, body="Owner files: rules/logs.md")
        self.github.epics.append(dict(task, labels={"nodes": [{"name": "approved"}]}))
        self.github.files = [{"filename": "rules/logs.md"}]
        code, text = self.run_script("merge", "50", "--check")
        self.assertEqual(code, 0, text)

    def test_two_issues_that_are_approved_one_by_one_share_a_pull_request(self):
        one = dict(self.github.epics[0], number=12, body="Owner files: rules/logs.md")
        two = dict(one, number=13, body="Owner files: rules/git-branches.md")
        for each in (one, two):
            each["labels"] = {"nodes": [{"name": "approved"}]}
        self.github.epics = [one]
        self.github.pr["commits"].append({"messageHeadline": "fix: two (#13)"})
        self.assert_refused("no approved issue for #13")
        self.github.epics = [one, two]
        self.github.files = [{"filename": "rules/logs.md"}, {"filename": "rules/git-branches.md"}]
        self.github.pr["changedFiles"] = 2
        self.github.pr["closingIssuesReferences"] = [{"number": 12}]
        code, text = self.run_script("merge", "50")
        self.assertEqual(code, 0, text)
        self.assertEqual([args[2] for args in self.github.writes[2:]], ["12", "13"])
        self.assertEqual(self.after, ["clean up", "merged 12", "merged 13", "next 13"])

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

    def test_the_claude_limits_do_not_stop_a_merge(self):
        # The work of the merging session moves the 5-hour use itself (#223).
        self.usage = "start: no (owner is active)"
        code, text = self.run_script("merge", "50")
        self.assertEqual(code, 0, text)
        self.assertIn("pr merge", self.github.verbs())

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


class RepoCase(Case):
    """A clone on the branch feat/12-one, with a remote that holds master."""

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


class CleanUpTest(RepoCase):
    def setUp(self):
        self.clean_up = approved_pr.clean_up  # the real one: setUp replaces it
        super().setUp()
        fake = Path(self.tmp.name) / "gh"
        self.head = self.git("rev-parse", "HEAD")
        prs = json.dumps([{"number": 50, "state": "MERGED", "headRefOid": self.head}])
        fake.write_text("#!/bin/sh\necho '%s'\n" % prs)
        fake.chmod(0o755)
        names = mock.patch.dict(os.environ, GH_REPO="adityaduggal/ai-coding", WORKTREE_CHECK_GH=str(fake))
        names.start()
        self.addCleanup(names.stop)
        # The squash merge on GitHub.
        self.git("checkout", "-q", "master")
        self.git("commit", "-q", "--allow-empty", "--no-verify", "-m", "feat: one (#12) (#50)")
        self.git("push", "-q", "origin", "master")
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.tree = Path(self.tmp.name) / "tree"
        self.git("worktree", "add", "-q", str(self.tree), "feat/12-one")
        self.pr = {"headRefName": "feat/12-one", "headRefOid": self.head}

    def run_clean_up(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.clean_up(self.pr)
        return out.getvalue()

    def branches(self):
        return self.git("for-each-ref", "--format=%(refname:short)", "refs/heads").split()

    def assert_stays(self, words):
        self.assertIn(words, self.run_clean_up())
        self.assertTrue(self.tree.is_dir())
        self.assertIn("feat/12-one", self.branches())

    def test_it_removes_only_this_worktree_and_branch_and_updates_master(self):
        other = Path(self.tmp.name) / "other"
        self.git("worktree", "add", "-q", str(other), "-b", "feat/13-two")
        text = self.run_clean_up()
        self.assertFalse(self.tree.exists(), text)
        self.assertTrue(other.is_dir())
        self.assertEqual(self.branches(), ["feat/13-two", "master"])
        self.assertEqual(self.git("log", "-1", "--format=%s", "master"), "feat: one (#12) (#50)")

    def test_a_dirty_worktree_stays(self):
        (self.tree / "new.txt").write_text("x")
        self.assert_stays("uncommitted")

    def test_a_worktree_with_an_ignored_env_file_stays(self):
        exclude = Path(self.git("rev-parse", "--git-common-dir"))
        (self.repo / exclude / "info" / "exclude").write_text(".env\n__pycache__/\n")
        (self.tree / "__pycache__").mkdir()
        (self.tree / "__pycache__" / "x.pyc").write_text("x")
        (self.tree / ".env").write_text("SITE=x")
        self.assert_stays("ignored files: .env")
        (self.tree / ".env").unlink()
        self.run_clean_up()
        self.assertFalse(self.tree.exists())

    def test_a_locked_worktree_stays(self):
        self.git("worktree", "lock", "--reason", "claude session (pid 1)", str(self.tree))
        self.assert_stays("locked")

    def test_a_commit_after_the_merge_stays(self):
        self.git("commit", "-q", "--allow-empty", "--no-verify", "-m", "fix: late (#12)", cwd=self.tree)
        self.assert_stays("after the merge")
        self.git("worktree", "remove", str(self.tree))
        self.assertIn("not in the pull request", self.run_clean_up())
        self.assertIn("feat/12-one", self.branches())

    def test_a_worktree_that_runs_the_command_stays(self):
        os.chdir(self.tree)
        self.assert_stays("Leave it first")

    def test_a_main_checkout_on_another_branch_is_not_changed(self):
        self.git("checkout", "-q", "-b", "fix/14-three")
        self.assertIn("fix/14-three", self.run_clean_up())
        self.assertEqual(self.git("log", "-1", "--format=%s", "master"), "start")

    def test_a_branch_in_the_main_checkout_stays(self):
        self.git("worktree", "remove", str(self.tree))
        self.git("checkout", "-q", "feat/12-one")
        self.assertIn("main checkout", self.run_clean_up())
        self.assertIn("feat/12-one", self.branches())


class OpenTest(RepoCase):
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
