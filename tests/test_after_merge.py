import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "after-merge.py"
FAKE_GH = """#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
if args[:1] == ["extension"]:
	ext = os.path.join(os.environ["FAKE_GH_DIR"], "ext")
	sys.stdout.write(open(ext).read() if os.path.exists(ext) else "")
	sys.exit(0)
if args[:2] == ["issue", "list"]:
	found = os.path.join(os.environ["FAKE_GH_DIR"], "list.json")
	if not os.path.exists(found):
		sys.exit(1)
	sys.stdout.write(open(found).read())
	sys.exit(0)
kind, number = args[0], args[2]
if args[:2] == ["pr", "list"]:
	prs = os.path.join(os.environ["FAKE_GH_DIR"], "prs.json")
	sys.stdout.write(open(prs).read() if os.path.exists(prs) else "[]")
	sys.exit(0)
path = os.path.join(os.environ["FAKE_GH_DIR"], "%s-%s.json" % (kind, number))
if not os.path.exists(path):
	sys.stderr.write("not found\\n")
	sys.exit(1)
sys.stdout.write(open(path).read())
"""


def issue(number, title, state="OPEN", labels=(), body=""):
    return {
        "number": number,
        "title": title,
        "state": state,
        "labels": [{"name": n} for n in labels],
        "body": body,
        "url": "https://github.com/o/r/issues/%d" % number,
    }


class MergedMessageTest(unittest.TestCase):
    def test_it_names_the_session_that_worked_on_the_branch(self):
        spec = importlib.util.spec_from_file_location("after_merge", ROOT / "scripts" / "after-merge.py")
        after_merge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(after_merge)
        pr = {
            "url": "https://github.com/owner/repo/pull/5",
            "number": 5,
            "title": "t",
            "headRefName": "fix/1-a",
        }
        asked = []
        worker = mock.Mock(worker_line=lambda *args: asked.append(args) or "💬 Session: aic-worker")
        with mock.patch.object(after_merge, "load_script", lambda name: worker):
            with mock.patch.object(after_merge.notify, "credentials", lambda: ("t", "1")):
                with mock.patch.object(after_merge.notify, "alert") as alert:
                    after_merge.tell_merged(pr, [1])
        self.assertEqual(asked, [("owner/repo", "fix/1-a")])
        self.assertIn("💬 Session: aic-worker", alert.call_args[0][0])


class AfterMergeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        gh = self.dir / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        self.put(
            "pr",
            84,
            {
                "number": 84,
                "title": "feat: session rules (#83)",
                "state": "MERGED",
                "mergedAt": "2026-12-11T01:11:01Z",
                "mergeCommit": {"oid": "6e5b15a1234"},
                "url": "https://github.com/o/r/pull/84",
                "body": "Closes #83\n\nRefs #34 and #30. Also see #999.",
                "closingIssuesReferences": [{"number": 83}],
            },
        )
        self.put(
            "issue",
            83,
            issue(83, "Add session rules", "CLOSED", ["type:feature"], "- [x] a\n- [x] b\n\nRefs #34, #50"),
        )
        self.put(
            "issue",
            34,
            issue(34, "Epic: Workflows", "OPEN", ["type:epic"], "- [ ] one\n  - [ ] nested\n- [x] done"),
        )
        self.put("issue", 30, issue(30, "Write env.md", "OPEN", ["type:feature"], "- [ ] list\n- [ ] note"))
        self.put("issue", 50, issue(50, "Add check-env", "OPEN", ["type:feature"], "- [ ] one"))

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, kind, number, data):
        (self.dir / ("%s-%d.json" % (kind, number))).write_text(json.dumps(data))

    def run_script(self, *args, cwd=None):
        env = dict(
            os.environ,
            FIND_GH=str(self.dir / "gh"),
            AFTER_MERGE_GH=str(self.dir / "gh"),
            FAKE_GH_DIR=str(self.dir),
            HOME=str(self.dir),
            WORKTREE_CHECK_GH=str(self.dir / "gh"),
        )
        env.pop("CLAUDE_CONFIG_DIR", None)
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env, cwd=cwd
        )

    def make_repo(self, branch, worktree=True):
        """A git repo with a branch, and a worktree that has it checked out."""
        repo = self.dir / "repo"
        git = lambda *a, cwd=repo: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)
        repo.mkdir()
        git("init", "-q")
        git("symbolic-ref", "HEAD", "refs/heads/master")
        git("-c", "user.email=a@b", "-c", "user.name=a", "commit", "-q", "--allow-empty", "-m", "init")
        if worktree:
            git("worktree", "add", "-q", "-b", branch, str(self.dir / "wt"))
        else:
            git("branch", branch)
        return repo

    def test_lists_each_linked_issue_with_state_and_open_tasks(self):
        result = self.run_script("84")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        self.assertIn("PR #84 merged", out)
        self.assertIn("#83 closed (closes)", out)
        self.assertIn("open tasks: 0", out)
        self.assertIn("#30 open (refs)", out)
        self.assertIn("open tasks: 2", out)

    def test_unknown_references_are_skipped(self):
        self.assertNotIn("#999", self.run_script("84").stdout)

    def test_epic_is_marked_and_a_parent_epic_of_a_linked_issue_is_found(self):
        out = self.run_script("84").stdout
        self.assertIn("#34 open (refs, epic)", out)
        self.assertEqual(out.count("#34 open"), 1)

    def test_nested_unchecked_tasks_are_counted(self):
        self.assertIn("open tasks: 2", self.run_script("84").stdout.split("#34 open")[1].splitlines()[0])

    def test_parent_epic_found_only_through_the_issue_body_is_listed(self):
        self.put(
            "pr",
            84,
            {
                "number": 84,
                "title": "feat: x",
                "state": "MERGED",
                "mergedAt": "2026-12-11T01:11:01Z",
                "mergeCommit": {"oid": "abc"},
                "url": "u",
                "body": "Closes #83",
                "closingIssuesReferences": [{"number": 83}],
            },
        )
        out = self.run_script("84").stdout
        self.assertIn("#34 open (epic of #83, epic)", out)

    def test_prints_what_to_do_and_asks_for_clear_last(self):
        lines = self.run_script("84").stdout.strip().splitlines()
        text = "\n".join(lines)
        self.assertIn("gh issue comment", text)
        self.assertIn("tick", text)
        self.assertIn("epic", text.lower())
        self.assertIn("/clear", lines[-1])

    def test_suggests_the_next_issues_and_the_session_command(self):
        found = [
            issue(30, "Write env.md", labels=["priority:P2"]),
            issue(83, "Add session rules", labels=["priority:P0"]),
            issue(91, "Later: x", labels=["priority:P0"]),
            issue(92, "After the rules", labels=["priority:P1"], body="Depends on #83"),
        ]
        (self.dir / "list.json").write_text(json.dumps(found))
        out = self.run_script("84").stdout
        self.assertIn('claude "work on o/r#92"', out)
        self.assertIn("#30 priority:P2", out)
        self.assertNotIn("#83 priority", out)
        self.assertIn("/clear", out.strip().splitlines()[-1])

    def test_a_failed_issue_list_says_so_and_exits_0(self):
        result = self.run_script("84")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("next-issue.py", result.stdout)

    def test_reminds_about_telegram_until_the_file_exists(self):
        out = self.run_script("84").stdout
        self.assertIn("Telegram", out)
        self.assertIn(str(ROOT / "scripts" / "setup-telegram.py"), out)
        config = self.dir / ".config" / "aic-loop" / "telegram.env"
        config.parent.mkdir(parents=True)
        config.touch()
        self.assertNotIn("Telegram", self.run_script("84").stdout)

    def test_an_approved_issue_is_not_edited(self):
        warning = "An edit of an approved issue cancels the approval"
        self.assertNotIn(warning, self.run_script("84").stdout)
        self.put("issue", 30, issue(30, "Write env.md", "OPEN", ["approved"], "- [ ] list"))
        out = self.run_script("84").stdout
        self.assertIn(warning, out)
        self.assertIn("#30 open (refs, approved: do not edit it)", out)

    def merged_pr_on(self, branch):
        data = json.loads((self.dir / "pr-84.json").read_text())
        data["headRefName"] = branch
        self.put("pr", 84, data)

    def test_prints_worktree_and_branch_cleanup_commands(self):
        repo = self.make_repo("feat/83-x")
        self.merged_pr_on("feat/83-x")
        out = self.run_script("84", cwd=repo).stdout
        wt = str((self.dir / "wt").resolve())
        self.assertIn("worktree-check.py %s" % wt, out)
        self.assertIn("git worktree remove %s" % wt, out)
        self.assertIn("git branch -D feat/83-x", out)
        self.assertIn("cd %s" % repo.resolve(), out)

    def test_prints_gh_poi_alternative(self):
        repo = self.make_repo("feat/83-x")
        self.merged_pr_on("feat/83-x")
        self.assertIn("gh poi", self.run_script("84", cwd=repo).stdout)

    def install_poi(self):
        (self.dir / "ext").write_text("gh poi\tseachicken/gh-poi\tv0.18.0\n")

    def cleanup_commands(self, out):
        lines = out[out.index("Cleanup:") : out.index("Then stop")].splitlines()[1:]
        return [line for line in lines if not line.startswith("#")]

    def test_with_gh_poi_suggests_it_instead_of_per_branch_commands(self):
        repo = self.make_repo("feat/83-x")
        self.merged_pr_on("feat/83-x")
        self.install_poi()
        out = self.run_script("84", cwd=repo).stdout
        self.assertEqual(
            self.cleanup_commands(out), ["cd %s" % repo.resolve(), "gh poi", "git fetch --prune && git pull"]
        )
        self.assertIn("end the Claude session", out)

    def test_without_gh_poi_names_the_install_command(self):
        repo = self.make_repo("feat/83-x")
        self.merged_pr_on("feat/83-x")
        out = self.run_script("84", cwd=repo).stdout
        self.assertIn("gh extension install seachicken/gh-poi", out)
        self.assertNotIn("worktrees stay", out)

    def test_branch_without_worktree_prints_no_worktree_commands(self):
        repo = self.make_repo("feat/83-x", worktree=False)
        self.merged_pr_on("feat/83-x")
        out = self.run_script("84", cwd=repo).stdout
        self.assertNotIn("git worktree remove", out)
        self.assertIn("git branch -D feat/83-x", out)

    def test_branch_already_gone_leaves_nothing_to_run(self):
        repo = self.make_repo("other", worktree=False)
        self.merged_pr_on("feat/83-x")
        out = self.run_script("84", cwd=repo).stdout
        self.assertNotIn("git branch -D", out)
        self.assertIn("no local branch feat/83-x is left", out)

    def test_a_worktree_that_is_not_safe_stays_and_is_named(self):
        repo = self.make_repo("feat/83-x")
        self.merged_pr_on("feat/83-x")
        out = self.run_script("84", cwd=repo).stdout
        self.assertTrue((self.dir / "wt").exists())
        self.assertIn("not cleaned up: the worktree", out)

    def test_it_removes_the_merged_worktree_and_branch_and_writes_the_global_settings(self):
        repo = self.make_repo("feat/83-x")
        git = lambda *a: subprocess.run(
            ["git", "-C", str(repo), *a], check=True, capture_output=True, text=True
        )
        remote = self.dir / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, capture_output=True)
        git("remote", "add", "origin", str(remote))
        git("push", "-q", "origin", "master")
        head = git("rev-parse", "feat/83-x").stdout.strip()
        (self.dir / "prs.json").write_text(
            json.dumps([{"number": 84, "state": "MERGED", "headRefOid": head}])
        )
        data = json.loads((self.dir / "pr-84.json").read_text())
        data.update(headRefName="feat/83-x", headRefOid=head, baseRefName="master")
        self.put("pr", 84, data)
        with mock.patch.dict(os.environ, GH_REPO="o/r"):
            out = self.run_script("84", cwd=repo).stdout
        self.assertFalse((self.dir / "wt").exists(), out)
        self.assertEqual(git("branch", "--list", "feat/83-x").stdout, "")
        self.assertIn("updated: master", out)
        self.assertTrue((self.dir / ".claude" / "settings.json").exists(), out)
        self.assertNotIn("gh poi", out)

    def test_not_merged_exits_1(self):
        self.put(
            "pr",
            85,
            {
                "number": 85,
                "title": "t",
                "state": "OPEN",
                "mergedAt": None,
                "mergeCommit": None,
                "url": "u",
                "body": "",
                "closingIssuesReferences": [],
            },
        )
        result = self.run_script("85")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not merged", result.stdout)

    def test_unknown_pr_exits_2(self):
        self.assertEqual(self.run_script("999").returncode, 2)

    def test_no_argument_exits_2(self):
        self.assertEqual(self.run_script().returncode, 2)


if __name__ == "__main__":
    unittest.main()
