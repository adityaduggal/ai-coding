import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "sync-repos.py"
BASE = "version-13"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class SyncReposTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.config = self.base / "repos.json"
        # global settings already in sync, so only the repo under test speaks
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.base / "claude"))
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "sync-settings.py"), "--global"],
            env=env,
            check=True,
            capture_output=True,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, name, dependent=False):
        """A clone of a bare remote, on BASE with one commit. Returns the clone path."""
        remote = self.base / (name + ".git")
        clone = self.base / name
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        subprocess.run(["git", "clone", "-q", str(remote), str(clone)], check=True, capture_output=True)
        for args in (
            ("config", "user.email", "t@example.com"),
            ("config", "user.name", "t"),
            ("checkout", "-q", "-b", BASE),
        ):
            git(clone, *args)
        (clone / "a.txt").write_text("1\n")
        if dependent:
            (clone / "pkg").mkdir()
            (clone / "pkg" / "hooks.py").write_text("")
        git(clone, "add", ".")
        git(clone, "commit", "-q", "-m", "one")
        git(clone, "push", "-q", "origin", BASE)
        self.repos = getattr(self, "repos", [])
        self.repos.append({"name": name, "path": str(clone), "base": BASE, "dependent": dependent})
        self.config.write_text(json.dumps({"repos": self.repos}))
        return clone

    def push_upstream_commit(self, clone, name="two"):
        """Another clone pushes a commit to the remote."""
        other = self.base / ("other-" + clone.name)
        subprocess.run(
            ["git", "clone", "-q", str(self.base / (clone.name + ".git")), str(other)],
            check=True,
            capture_output=True,
        )
        for args in (
            ("config", "user.email", "t@example.com"),
            ("config", "user.name", "t"),
            ("checkout", "-q", BASE),
        ):
            git(other, *args)
        (other / (name + ".txt")).write_text("x\n")
        git(other, "add", ".")
        git(other, "commit", "-q", "-m", name)
        git(other, "push", "-q", "origin", BASE)

    def run_sync(self, *args, stdin=None):
        env = dict(
            os.environ,
            SYNC_REPOS_CONFIG=str(self.config),
            GH_SSH_CMD="/nonexistent",
            CLAUDE_CONFIG_DIR=str(self.base / "claude"),
        )
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env, input=stdin
        )

    def test_clean_repo_on_base_is_fast_forwarded(self):
        clone = self.make("ai-coding")
        self.push_upstream_commit(clone)
        result = self.run_sync()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ai-coding: pulled 1 commit into %s" % BASE, result.stdout)
        self.assertTrue((clone / "two.txt").exists())

    def test_up_to_date_prints_nothing(self):
        self.make("ai-coding")
        result = self.run_sync()
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_repo_on_a_feature_branch_gets_its_base_updated_without_touching_the_work(self):
        clone = self.make("ai-coding")
        git(clone, "checkout", "-q", "-b", "feat/1-x")
        (clone / "wip.txt").write_text("uncommitted\n")
        self.push_upstream_commit(clone)
        result = self.run_sync()
        self.assertIn("updated local %s" % BASE, result.stdout)
        self.assertEqual(git(clone, "branch", "--show-current"), "feat/1-x")
        self.assertTrue((clone / "wip.txt").exists())
        self.assertEqual(git(clone, "rev-list", "--count", BASE), "2")

    def test_dirty_repo_on_base_is_not_pulled_and_is_reported(self):
        clone = self.make("ai-coding")
        (clone / "a.txt").write_text("edited\n")
        self.push_upstream_commit(clone)
        result = self.run_sync()
        self.assertEqual(result.returncode, 1)
        self.assertIn("not pulled", result.stdout)
        self.assertIn("uncommitted", result.stdout)
        self.assertEqual((clone / "a.txt").read_text(), "edited\n")

    def test_diverged_base_is_not_touched(self):
        clone = self.make("ai-coding")
        (clone / "local.txt").write_text("l\n")
        git(clone, "add", ".")
        git(clone, "commit", "-q", "-m", "local")
        self.push_upstream_commit(clone)
        result = self.run_sync()
        self.assertEqual(result.returncode, 1)
        self.assertIn("diverged", result.stdout)

    def test_missing_repo_is_skipped(self):
        self.make("ai-coding")
        self.repos.append({"name": "gone", "path": str(self.base / "gone"), "base": BASE})
        self.config.write_text(json.dumps({"repos": self.repos}))
        self.assertEqual(self.run_sync().stdout, "")

    def test_fetch_failure_is_reported(self):
        clone = self.make("ai-coding")
        git(clone, "remote", "set-url", "origin", str(self.base / "nope.git"))
        result = self.run_sync()
        self.assertEqual(result.returncode, 1)
        self.assertIn("ai-coding: cannot fetch", result.stdout)

    def test_check_changes_nothing(self):
        clone = self.make("ai-coding")
        self.push_upstream_commit(clone)
        result = self.run_sync("--check")
        self.assertIn("would pull 1 commit", result.stdout)
        self.assertFalse((clone / "two.txt").exists())

    def settings(self, repo):
        return json.loads((repo / ".claude" / "settings.json").read_text())

    def test_dependent_repo_gets_its_settings_written_and_is_told_to_commit(self):
        clone = self.make("rigpl-erpnext", dependent=True)
        result = self.run_sync()
        self.assertIn("Bash(git commit *)", self.settings(clone)["permissions"]["allow"])
        self.assertIn("is not committed: commit it", result.stdout)

    def test_check_writes_no_settings(self):
        clone = self.make("rigpl-erpnext", dependent=True)
        self.assertIn("needs:", self.run_sync("--check").stdout)
        self.assertFalse((clone / ".claude").exists())

    def test_the_session_project_gets_its_settings(self):
        app = self.base / "app"
        (app / "pkg").mkdir(parents=True)
        (app / "pkg" / "hooks.py").write_text("")
        subprocess.run(["git", "init", "-q"], cwd=app, check=True)
        self.config.write_text(json.dumps({"repos": []}))
        self.run_sync("--hook", stdin=json.dumps({"cwd": str(app / "pkg")}))
        self.assertTrue((app / ".claude" / "settings.json").exists())

    def committed_settings(self):
        """An app clone with old settings committed, pushed to the remote."""
        clone = self.make("rigpl-erpnext", dependent=True)
        (clone / ".claude").mkdir()
        (clone / ".claude" / "settings.json").write_text(
            json.dumps({"permissions": {"ask": ["Bash(git commit *)", "Bash(mine *)"]}})
        )
        git(clone, "add", ".claude")
        git(clone, "commit", "-q", "-m", "settings")
        git(clone, "push", "-q", "origin", BASE)
        return clone

    def test_retired_rule_is_removed_and_own_rule_stays(self):
        clone = self.committed_settings()
        self.run_sync()
        ask = self.settings(clone)["permissions"]["ask"]
        self.assertNotIn("Bash(git commit *)", ask)
        self.assertIn("Bash(mine *)", ask)
        self.assertFalse((clone / ".claude" / "settings.json.bak").exists())

    def test_uncommitted_sync_change_does_not_block_the_pull(self):
        clone = self.committed_settings()
        self.run_sync()
        self.push_upstream_commit(clone)
        self.assertIn("pulled 1 commit", self.run_sync().stdout)

    def test_a_hand_edit_of_the_settings_still_blocks_the_pull(self):
        clone = self.committed_settings()
        self.run_sync()
        data = self.settings(clone)
        data["model"] = "x"
        (clone / ".claude" / "settings.json").write_text(json.dumps(data))
        self.push_upstream_commit(clone)
        self.assertIn("uncommitted changes", self.run_sync().stdout)

    def test_hook_prints_session_start_json_only_when_there_is_something(self):
        clone = self.make("ai-coding")
        self.assertEqual(self.run_sync("--hook", stdin="{}").stdout, "")
        self.push_upstream_commit(clone)
        out = json.loads(self.run_sync("--hook", stdin="{}").stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "SessionStart")
        self.assertIn("pulled 1 commit", out["additionalContext"])

    def test_hook_fails_open_on_bad_input(self):
        result = self.run_sync("--hook", stdin="not json")
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    SOURCE = "scripts/lib/collapse_guide.py"
    TARGET = "pkg/utils/collapse_guide.py"

    def make_app(self):
        clone = self.make("app", dependent=True)
        self.repos[-1]["copies"] = {self.SOURCE: self.TARGET}
        self.config.write_text(json.dumps({"repos": self.repos}))
        return clone

    def test_copy_shared_writes_the_file_with_a_header(self):
        clone = self.make_app()
        git(clone, "checkout", "-q", "-b", "feat/1-x")
        result = self.run_sync("--copy-shared", "app")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = (clone / self.TARGET).read_text()
        self.assertIn("Do not edit", text.splitlines()[0])
        self.assertTrue(text.endswith((ROOT / self.SOURCE).read_text()))
        self.assertNotIn("differs from ai-coding", self.run_sync().stdout)

    def test_copy_shared_takes_another_checkout(self):
        self.make_app()
        other = self.base / "worktree"
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        git(other, "checkout", "-q", "-b", "feat/1-x")
        self.assertEqual(self.run_sync("--copy-shared", "app", str(other)).returncode, 0)
        self.assertTrue((other / self.TARGET).is_file())

    def test_copy_shared_refuses_the_base_branch_and_an_unknown_repo(self):
        clone = self.make_app()
        self.assertEqual(self.run_sync("--copy-shared", "app").returncode, 1)
        self.assertFalse((clone / self.TARGET).exists())
        self.assertEqual(self.run_sync("--copy-shared", "nothing").returncode, 1)

    def test_old_copy_is_reported_and_tabs_are_not_drift(self):
        clone = self.make_app()
        git(clone, "checkout", "-q", "-b", "feat/1-x")
        self.assertNotIn("differs from ai-coding", self.run_sync().stdout)  # no copy yet
        self.run_sync("--copy-shared", "app")
        target = clone / self.TARGET
        target.write_text(target.read_text().replace("    ", "\t"))
        self.assertNotIn("differs from ai-coding", self.run_sync().stdout)
        target.write_text(target.read_text() + "x = 1\n")
        self.assertIn("app: %s differs from ai-coding" % self.TARGET, self.run_sync().stdout)


if __name__ == "__main__":
    unittest.main()
