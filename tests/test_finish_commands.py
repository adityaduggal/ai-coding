import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "finish-commands.py"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class FinishCommandsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.remote = base / "remote.git"
        git(base, "init", "-q", "--bare", str(self.remote))
        self.repo = base / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        git(self.repo, "remote", "add", "gh", "git@github.com:owner/demo.git")
        (self.repo / "a.txt").write_text("a\n")
        git(self.repo, "add", "a.txt")
        git(self.repo, "commit", "-q", "-m", "init")
        self.wt = base / "wt"
        git(self.repo, "worktree", "add", "-q", "-b", "feat/1-x", str(self.wt))
        self.fake_gh = base / "gh"
        self.set_prs([{"number": 7, "state": "OPEN", "headRefOid": "0" * 40}])

    def tearDown(self):
        self.tmp.cleanup()

    def set_prs(self, prs):
        self.prs = prs
        self.set_gh()

    def set_gh(self, poi=False, delete_on_merge=None, auto=True, readable=True, base_repo="owner/demo"):
        """A fake gh. Only base_repo has the PRs and these settings; other repos have the opposite ones."""
        base = Path(self.tmp.name)
        (base / "prs.json").write_text(json.dumps(self.prs))
        (base / "ext").write_text("gh poi\tseachicken/gh-poi\tv0.18.0\n" if poi else "")
        settings = {"allow_auto_merge": auto, "delete_branch_on_merge": delete_on_merge}
        other = {"allow_auto_merge": not auto, "delete_branch_on_merge": not delete_on_merge}
        view = "echo '%s'" % json.dumps(settings) if readable else "exit 1"
        self.fake_gh.write_text(
            '#!/bin/sh\ncase "$*" in\n'
            "extension*) cat %s ;;\n"
            "'api repos/%s') %s ;;\n"
            "api*) echo '%s' ;;\n"
            "*'-R %s '*) cat %s ;;\n"
            "*) echo '[]' ;;\nesac\n"
            % (base / "ext", base_repo, view, json.dumps(other), base_repo, base / "prs.json")
        )
        self.fake_gh.chmod(0o755)

    def run_script(self, branch="feat/1-x"):
        env = dict(os.environ, WORKTREE_CHECK_GH=str(self.fake_gh), HOME=self.tmp.name)
        return subprocess.run(
            [sys.executable, str(SCRIPT), branch], cwd=self.wt, capture_output=True, text=True, env=env
        )

    def commands(self, out):
        return [line for line in out.splitlines() if line and not line.startswith("#")]

    def app_branch(self, files, kind="frappe-app"):
        """Commit the app on main, then the files on the branch."""
        (self.repo / "ai-coding.json").write_text(json.dumps({"type": kind, "base_branch": "main"}))
        (self.repo / "demo").mkdir(exist_ok=True)
        (self.repo / "demo" / "hooks.py").write_text("")
        git(self.repo, "add", "ai-coding.json", "demo")
        git(self.repo, "commit", "-q", "-m", "app")
        git(self.wt, "merge", "-q", "main")
        (self.repo / ".env").write_text("SITE=dev.local\nBENCH_PATH=/srv/bench\n")
        for name in files:
            (self.wt / name).parent.mkdir(parents=True, exist_ok=True)
            (self.wt / name).write_text("x\n")
        git(self.wt, "add", "-A")
        git(self.wt, "commit", "-q", "-m", "change")

    def run_test_mode(self):
        env = {k: v for k, v in os.environ.items() if k not in ("SITE", "BENCH_PATH")}
        args = [sys.executable, str(SCRIPT), "--test", "feat/1-x"]
        return subprocess.run(args, cwd=self.wt, capture_output=True, text=True, env=env)

    def test_test_mode_prints_the_local_test_commands(self):
        folder = "demo/demo/doctype/item_x/"
        self.app_branch(
            [
                folder + "item_x.json",
                folder + "item_x.py",
                folder + "test_item_x.py",
                "demo/public/js/a.js",
                "demo/demo/report/sales_y/sales_y.js",
            ]
        )
        result = self.run_test_mode()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.commands(result.stdout),
            [
                "cd /srv/bench",
                "git -C %s switch --detach feat/1-x" % self.repo,
                "bench --site dev.local migrate",
                "bench build --app demo",
                "bench restart",
                "bench --site dev.local run-tests --app demo --module demo.demo.doctype.item_x.test_item_x --skip-before-tests --skip-test-records",
                "git -C %s switch main" % self.repo,
                "bench --site dev.local migrate",
                "bench build --app demo",
                "bench restart",
            ],
        )
        self.assertIn("Patch Log", result.stdout)
        self.assertIn("# Check in the browser: DocType item_x, Report sales_y", result.stdout)
        self.assertNotIn("--doctype", result.stdout)

    def test_test_mode_without_test_module_says_so(self):
        self.app_branch(["demo/patches.txt"])
        out = self.run_test_mode().stdout
        self.assertIn("bench --site dev.local migrate", out)
        self.assertIn("# No test module", out)
        for absent in ("run-tests", "bench build", "bench restart", "Check in the browser"):
            self.assertNotIn(absent, out)

    def test_test_mode_runs_the_matching_test_of_a_changed_file(self):
        (self.repo / "demo" / "tests").mkdir(parents=True)
        (self.repo / "demo" / "tests" / "test_api.py").write_text("")
        self.app_branch(["demo/api.py"])
        self.assertIn("--module demo.tests.test_api ", self.run_test_mode().stdout)

    def test_test_mode_migrates_for_hooks_fixtures_and_app_json(self):
        for name in (
            "demo/hooks.py",
            "demo/fixtures/role.csv",
            "fixtures/role.json",
            "demo/demo/custom/item.json",
        ):
            with self.subTest(name=name):
                self.tearDown()
                self.setUp()
                self.app_branch([name])
                self.assertIn("bench --site dev.local migrate", self.run_test_mode().stdout)

    def test_test_mode_does_not_migrate_for_other_json(self):
        self.app_branch(["package.json", "demo/public/a.json"])
        out = self.run_test_mode().stdout
        self.assertNotIn("migrate", out)
        self.assertNotIn("Patch Log", out)

    def test_test_mode_matches_only_tests_near_the_changed_file(self):
        for name in ("demo/other/tests/test_api.py", "demo/tests/test_api.py", "scripts/test_api.py"):
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text("")
        git(self.repo, "add", "scripts")
        self.app_branch(["demo/x/api.py", "scripts/test_tool.py"])
        self.assertNotIn("run-tests", self.run_test_mode().stdout)

    def test_test_mode_without_ai_coding_json_in_an_app_names_setup_repo(self):
        self.app_branch(["demo/api.py"])
        (self.repo / "ai-coding.json").unlink()
        result = self.run_test_mode()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(result.stdout.strip().splitlines()), 1)
        self.assertIn("setup-repo.py", result.stdout)

    def test_test_mode_needs_site_and_bench_path(self):
        self.app_branch(["demo/api.py"])
        (self.repo / ".env").unlink()
        result = self.run_test_mode()
        self.assertEqual(result.returncode, 1)
        self.assertIn("SITE", result.stdout)

    def test_test_mode_in_a_tooling_repo_prints_one_line(self):
        self.app_branch(["demo/api.py"], kind="tooling")
        result = self.run_test_mode()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.strip().splitlines()), 1)
        self.assertIn("not a frappe-app", result.stdout)

    def test_prints_the_commands_in_order(self):
        git(self.wt, "push", "-q", "origin", "feat/1-x")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = [l.split("   #")[0] for l in self.commands(result.stdout)]
        self.assertEqual(
            lines,
            [
                "cd %s" % self.repo,
                "gh pr ready 7 && gh pr merge 7 --squash --auto",
                "git worktree remove %s" % self.wt,
                "git branch -D feat/1-x",
                "git push origin --delete feat/1-x",
                "git fetch --prune && git pull",
            ],
        )
        self.assertIn("worktree-check", result.stdout)

    def test_with_gh_poi_prints_only_merge_poi_and_pull(self):
        git(self.wt, "push", "-q", "origin", "feat/1-x")
        self.set_gh(poi=True, delete_on_merge=True)
        out = self.run_script().stdout
        self.assertEqual(
            self.commands(out),
            [
                "cd %s" % self.repo,
                "gh pr ready 7 && gh pr merge 7 --squash --auto",
                "gh poi",
                "git fetch --prune && git pull",
            ],
        )

    def test_the_next_commands_wait_for_the_merge_and_the_session(self):
        for poi in (True, False):
            self.set_gh(poi=poi)
            out = self.run_script().stdout
            wait = out.index("shows the PR merged")
            self.assertLess(out.index("--squash --auto"), wait)
            self.assertLess(wait, out.index("gh poi" if poi else "git worktree remove"))
            self.assertIn("session that owns the worktree has ended", out)

    def test_with_gh_poi_the_lock_notice_stays(self):
        self.set_gh(poi=True)
        git(
            self.repo,
            "worktree",
            "lock",
            "--reason",
            "claude session feat/1-x (pid 4242 start 1)",
            str(self.wt),
        )
        self.assertIn("git worktree unlock %s" % self.wt, self.run_script().stdout)

    def test_remote_delete_only_when_github_keeps_the_branch(self):
        git(self.wt, "push", "-q", "origin", "feat/1-x")
        for poi in (True, False):
            for setting, printed in ((True, False), (False, True), (None, True)):
                self.set_gh(poi=poi, delete_on_merge=setting)
                out = self.run_script().stdout
                self.assertEqual("git push origin --delete feat/1-x" in out, printed, (poi, setting))

    def test_auto_only_when_the_repo_allows_it(self):
        for auto, readable in ((True, True), (False, True), (True, False)):
            self.set_gh(auto=auto, readable=readable)
            out = self.run_script().stdout
            line = "gh pr ready 7 && gh pr merge 7 --squash"
            self.assertIn(line + (" --auto" if auto and readable else "") + "\n", out)
            self.assertEqual("--auto" in out, auto and readable, out)

    def test_unreadable_settings_print_the_remote_delete(self):
        git(self.wt, "push", "-q", "origin", "feat/1-x")
        self.set_gh(delete_on_merge=True, readable=False)
        self.assertIn("git push origin --delete feat/1-x", self.run_script().stdout)

    def test_settings_come_from_the_base_repo_not_the_fork(self):
        # app repos: origin is the fork and holds the branch, upstream has the PR
        git(self.repo, "remote", "remove", "gh")
        git(self.repo, "remote", "add", "fork", "git@github.com:aaa/demo.git")
        git(self.repo, "remote", "add", "upstream", "git@github.com:owner/demo.git")
        git(self.wt, "push", "-q", "origin", "feat/1-x")
        git(self.repo, "config", "branch.feat/1-x.remote", "origin")
        for delete, printed in ((False, True), (True, False)):
            self.set_gh(delete_on_merge=delete, auto=True)
            out = self.run_script().stdout
            self.assertIn("--squash --auto", out)
            self.assertEqual("git push origin --delete feat/1-x" in out, printed, out)

    def test_a_repo_with_only_upstream_gets_upstream_commands(self):
        git(self.repo, "remote", "rename", "origin", "upstream")
        git(self.wt, "push", "-q", "upstream", "feat/1-x")
        out = self.run_script().stdout
        self.assertIn("git push upstream --delete feat/1-x", out)
        self.assertNotIn("origin", out)

    def test_synced_settings_are_dropped_before_the_worktree_is_removed(self):
        (self.wt / "hooks.py").write_text("")
        git(self.wt, "add", "hooks.py")
        git(self.wt, "commit", "-q", "-m", "app")
        subprocess.run(
            [sys.executable, str(SCRIPT.parent / "sync-settings.py"), str(self.wt)],
            check=True,
            capture_output=True,
        )
        out = self.run_script().stdout
        self.assertLess(out.index("rm %s/.claude/settings.json" % self.wt), out.index("git worktree remove"))
        self.assertNotIn("uncommitted", out)
        self.set_gh(poi=True)
        out = self.run_script().stdout
        self.assertLess(out.index("rm %s/.claude/settings.json" % self.wt), out.index("\ngh poi\n"))

    def test_no_delete_command_when_remote_branch_is_gone(self):
        result = self.run_script()
        self.assertNotIn("--delete", result.stdout)

    def test_locked_worktree_prints_pid_and_unlock(self):
        git(
            self.repo,
            "worktree",
            "lock",
            "--reason",
            "claude session feat/1-x (pid 4242 start 1)",
            str(self.wt),
        )
        result = self.run_script()
        self.assertIn("pid 4242", result.stdout)
        self.assertIn("git worktree unlock %s" % self.wt, result.stdout)

    def test_no_open_pr_prints_no_merge_command(self):
        self.set_prs([])
        result = self.run_script()
        self.assertNotIn("gh pr merge", result.stdout)
        self.assertIn("No open pull request", result.stdout)

    def test_branch_without_worktree_skips_remove(self):
        git(self.repo, "branch", "feat/2-y")
        result = self.run_script("feat/2-y")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("worktree remove", result.stdout)

    def test_unknown_branch_fails(self):
        self.assertEqual(self.run_script("nope").returncode, 1)

    def test_it_runs_nothing_that_changes_the_repo(self):
        before = git(self.repo, "branch", "--list")
        self.run_script()
        self.assertEqual(git(self.repo, "branch", "--list"), before)
        self.assertTrue(self.wt.exists())


if __name__ == "__main__":
    unittest.main()
