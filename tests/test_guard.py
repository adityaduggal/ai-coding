import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("guard", SCRIPT)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def run(*args, stdin=None, cwd=None):
    env = dict(os.environ)
    env.pop("FRAPPE_MAJOR", None)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], input=stdin, capture_output=True, text=True, cwd=cwd, env=env
    )


class SegmentsTest(unittest.TestCase):
    def test_splits_on_operators_and_newlines(self):
        segs = guard.segments("cd /x && git status; echo a | head\nls")
        self.assertEqual([s[0] for s in segs], ["cd", "git", "echo", "head", "ls"])

    def test_quoted_text_stays_one_token(self):
        segs = guard.segments('gh issue create --body "run bench migrate; then rm -rf /"')
        self.assertEqual(len(segs), 1)

    def test_drops_prefixes_and_env(self):
        self.assertEqual(guard.segments("FOO=1 sudo rtk bypass bench migrate")[0][:2], ["bench", "migrate"])

    def test_checks_inside_bash_c(self):
        self.assertEqual(guard.segments("bash -c 'bench migrate'")[0][:2], ["bench", "migrate"])

    def test_skips_heredoc_body(self):
        segs = guard.segments("cat > f.md <<'EOF'\nbench migrate\nEOF\nls")
        self.assertEqual([s[0] for s in segs], ["cat", "ls"])


class RepoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.plain = Path(self.tmp.name) / "plain"
        self.app = Path(self.tmp.name) / "app"
        for repo, branch in ((self.plain, "feat/x"), (self.app, "version-13")):
            repo.mkdir()
            git(repo, "init", "-q")
            git(repo, "symbolic-ref", "HEAD", f"refs/heads/{branch}")
        (self.app / "pkg").mkdir()
        (self.app / "pkg" / "hooks.py").write_text("")

    def tearDown(self):
        self.tmp.cleanup()

    def test_branch_condition(self):
        self.assertEqual(run("--check", "git push", "--cwd", str(self.app)).returncode, 2)
        self.assertEqual(run("--check", "git push", "--cwd", str(self.plain)).returncode, 0)

    def test_no_commit_or_local_merge_on_a_protected_branch(self):
        for command in (
            "git commit -m x",
            "git -C . commit -m x",
            "git merge feat/1-x",
            "git merge --no-ff feat/1-x",
        ):
            self.assertEqual(run("--check", command, "--cwd", str(self.app)).returncode, 2, command)
            self.assertEqual(run("--check", command, "--cwd", str(self.plain)).returncode, 0, command)

    def test_log_with_the_word_commit_is_allowed_on_a_protected_branch(self):
        self.assertEqual(run("--check", "git log --grep commit", "--cwd", str(self.app)).returncode, 0)

    def test_a_pr_is_always_created_as_a_draft(self):
        for command in (
            "gh pr create --title x --body y",
            "gh pr create",
            "gh pr create --base master --head feat/1-x",
        ):
            self.assertEqual(run("--check", command, "--cwd", str(self.plain)).returncode, 2, command)
        for command in ("gh pr view 5", "gh pr list"):
            self.assertEqual(run("--check", command, "--cwd", str(self.plain)).returncode, 0, command)

    def test_an_issue_is_always_created_with_a_priority_label(self):
        for command in (
            "gh issue create --title t --body b",
            "gh issue new --title t",
            "gh issue create --title t --body 'priority:P1 is in the text only'",
            "gh issue create --label type:bug",
        ):
            self.assertEqual(run("--check", command, "--cwd", str(self.plain)).returncode, 2, command)
        for command in (
            "gh issue create --title t --label priority:P2",
            "gh issue create -t t -l type:bug -l priority:P0",
            "gh issue create -t t --label=priority:P1",
            "gh issue create -t t --label 'good first issue,priority:P3'",
            "gh issue list",
        ):
            self.assertEqual(run("--check", command, "--cwd", str(self.plain)).returncode, 0, command)

    def check_codes(self, code, commands):
        for command in commands:
            self.assertEqual(run("--check", command, "--cwd", str(self.plain)).returncode, code, command)

    def test_a_label_after_a_multi_line_body_counts(self):
        self.check_codes(
            0,
            (
                'gh issue create --title t --body "one\ntwo" --label priority:P2',
                "gh issue create --title t --body \"$(cat <<'EOF'\none\ntwo\nEOF\n)\" --label priority:P2",
            ),
        )

    def test_a_label_after_a_line_continuation_counts(self):
        self.check_codes(0, ("gh issue create --title t \\\n  --label priority:P2",))

    def test_repo_option_before_the_subcommand_is_checked(self):
        self.check_codes(2, ("gh -R o/r issue create -t t", "gh issue -R o/r create -t t"))
        self.check_codes(0, ("gh -R o/r issue create -t t -l priority:P2",))

    def test_label_text_in_title_or_body_is_not_a_label(self):
        self.check_codes(
            2,
            (
                "gh issue create --title 'x --label priority:P1'",
                "gh issue create -t t --body 'add -l priority:P1'",
                "gh issue create --title --label=priority:P1",
                "gh issue create -t t --body-file -lpriority:P1",
            ),
        )
        self.check_codes(0, ("gh issue create --help",))

    def test_creating_a_draft_pr_asks_the_follow_up_question_first(self):
        for command in (
            "gh pr create --draft --title x",
            "gh pr create --title x --draft",
            "gh pr create -d --title x",
        ):
            result = run("--check", command, "--cwd", str(self.plain))
            self.assertEqual(result.returncode, 1, command)
            self.assertIn("anything else", result.stdout)
            self.assertIn("pr-preview.py", result.stdout)

    def test_deny_beats_ask(self):
        hits = [{"id": "a", "action": "ask", "message": "m"}, {"id": "d", "action": "deny", "message": "n"}]
        action, reason = guard.decide(hits)
        self.assertEqual(action, "deny")
        self.assertIn("[d]", reason)
        self.assertNotIn("[a]", reason)

    def test_rm_rf_is_denied_also_inside_temp(self):
        target = Path(tempfile.gettempdir()) / "guard-test-dir"
        self.assertEqual(run("--check", f"rm -rf {target}", "--cwd", str(self.plain)).returncode, 2)
        self.assertEqual(run("--check", "rm -rf /home/nobody/build", "--cwd", str(self.plain)).returncode, 2)

    def test_worktree_remove_runs_the_check(self):
        result = run("--check", f"git worktree remove {self.plain}", "--cwd", str(self.plain))
        self.assertEqual(result.returncode, 2)
        self.assertIn("worktree-remove-unmerged", result.stdout)

    @unittest.skipUnless(
        os.environ.get("GITLEAKS_BIN") or shutil.which("gitleaks"), "gitleaks is not installed"
    )
    def test_pii_in_issue_body_and_body_file(self):
        pan = "".join(["Z", "Z", "Z", "P", "Z", "9", "9", "9", "9", "Z"])
        self.assertEqual(
            run(
                "--check", f"gh issue create --title t --body 'pan {pan}'", "--cwd", str(self.plain)
            ).returncode,
            2,
        )
        body = self.plain / "body.md"
        body.write_text(f"pan {pan}\n")
        self.assertEqual(
            run("--check", "gh pr comment 5 --body-file body.md", "--cwd", str(self.plain)).returncode, 2
        )
        self.assertEqual(
            run(
                "--check",
                "gh issue create --title t --label priority:P2 --body clean",
                "--cwd",
                str(self.plain),
            ).returncode,
            0,
        )

    def test_hook_output_format(self):
        payload = json.dumps(
            {"tool_name": "Bash", "tool_input": {"command": "git push origin master"}, "cwd": str(self.plain)}
        )
        out = json.loads(run(stdin=payload).stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertEqual(out["hookEventName"], "PreToolUse")

    def test_hook_checks_the_powershell_tool_too(self):
        payload = json.dumps(
            {
                "tool_name": "PowerShell",
                "tool_input": {"command": "git push origin master"},
                "cwd": str(self.plain),
            }
        )
        out = json.loads(run(stdin=payload).stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")

    def test_hook_allow_prints_nothing(self):
        payload = json.dumps(
            {"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": str(self.plain)}
        )
        result = run(stdin=payload)
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_hook_fails_open(self):
        result = run(stdin="not json")
        self.assertEqual(result.returncode, 0)
        self.assertIn("action allowed", result.stderr)


class OncePerSessionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "skills" / "demo").mkdir(parents=True)
        self.skill = self.repo / "skills" / "demo" / "SKILL.md"
        self.skill.write_text("x\n")
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/feat/x")

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, session):
        payload = {"tool_name": "Edit", "tool_input": {"file_path": str(self.skill)}, "cwd": str(self.repo)}
        if session:
            payload["session_id"] = session
        env = dict(os.environ, TMPDIR=self.tmp.name)
        env.pop("FRAPPE_MAJOR", None)
        return subprocess.run(
            [sys.executable, str(SCRIPT)], input=json.dumps(payload), capture_output=True, text=True, env=env
        ).stdout

    def test_asks_on_the_first_skill_edit_of_a_session_only(self):
        out = json.loads(self.hook("s1"))["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "ask")
        for text in ("skill-guidelines", "skill-creator", "writing-skills", "500", "1024", "Use when"):
            self.assertIn(text, out["permissionDecisionReason"])
        self.assertEqual(self.hook("s1"), "")
        self.assertIn("ask", self.hook("s2"))

    def test_without_a_session_id_it_always_asks(self):
        self.assertIn("ask", self.hook(None))
        self.assertIn("ask", self.hook(None))


class TempWriteOnProtectedBranchTest(unittest.TestCase):
    """A temp file written through a shell variable is not a repo edit."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "tool"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/master")
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts" / "guard.py").write_text("")  # marks the tooling layer
        (self.repo / "ai-coding.json").write_text(
            json.dumps({"type": "tooling", "base_branch": "master", "protected_branches": ["master"]})
        )

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, command):
        return run("--check", command, "--cwd", str(self.repo)).returncode

    def test_variable_that_points_to_temp_is_allowed(self):
        for command in (
            'o=$(mktemp); echo x > "$o" && gh issue create --title t --label priority:P2 --body-file "$o"',
            'o=/tmp/body.md; echo x > "$o"',
            'o="$TMPDIR/body.md" && echo x >> "${o}"',
            'echo x > "$TMPDIR/body.md"',
        ):
            with unittest.mock.patch.dict(os.environ, {"TMPDIR": "/tmp"}):
                self.assertEqual(self.check(command), 0, command)

    def test_write_into_the_repo_stays_denied(self):
        for command in ("echo x > notes.py", 'o=notes.py; echo x > "$o"', 'echo x > "$UNKNOWN_VAR"'):
            self.assertEqual(self.check(command), 2, command)


class InlineRuleTests(unittest.TestCase):
    def test_every_rule_passes_its_tests(self):
        result = run("--test")
        self.assertEqual(result.returncode, 0, result.stdout)


class BranchStopTest(unittest.TestCase):
    """The hard stop: no new branch while branch-check.py finds an old one."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        for args in (
            ("init", "-q"),
            ("symbolic-ref", "HEAD", "refs/heads/main"),
            ("config", "user.email", "t@example.com"),
            ("config", "user.name", "t"),
        ):
            git(self.repo, *args)
        (self.repo / "a.txt").write_text("a\n")
        git(self.repo, "add", "a.txt")
        git(self.repo, "commit", "-q", "-m", "init")
        self.gh = base / "gh"
        self.gh.write_text("#!/bin/sh\necho '[]'\n")
        self.gh.chmod(0o755)
        self.env = unittest.mock.patch.dict(
            os.environ, {"WORKTREE_CHECK_GH": str(self.gh), "GH_REPO": "owner/demo"}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def check(self, command):
        return run("--check", command, "--cwd", str(self.repo))

    def test_new_branch_is_allowed_when_no_old_branch_exists(self):
        self.assertEqual(self.check("git checkout -b feat/2-x").returncode, 0)

    def test_new_branch_is_denied_while_an_old_branch_has_no_pr(self):
        git(self.repo, "branch", "feat/1-old")
        for command in (
            "git checkout -b feat/2-x",
            "git switch -c feat/2-x",
            f"git worktree add {self.repo}/../w",
        ):
            result = self.check(command)
            self.assertEqual(result.returncode, 2, command)
            self.assertIn("old-branches-unfinished", result.stdout)

    def test_other_git_commands_are_allowed_while_an_old_branch_exists(self):
        git(self.repo, "branch", "feat/1-old")
        self.assertEqual(self.check("git checkout feat/1-old").returncode, 0)
        self.assertEqual(self.check("git status").returncode, 0)


if __name__ == "__main__":
    unittest.main()
