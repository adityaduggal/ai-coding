import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import envfixture  # noqa: E402
from envfixture import VALUES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "env-prompt.py"


class EnvPromptTest(unittest.TestCase):
    """UserPromptSubmit hook: a failing env is stated on every prompt, optional hints once per session."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state"
        self.gh = str(Path(self.tmp.name) / "gh")
        self.ssh = Path(self.tmp.name) / "ssh"
        self.fake_ssh("Hi someone! You have successfully authenticated.", 1)
        self.bench, self.repo = envfixture.build(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write_env(self, **overrides):
        envfixture.write_env(self.repo, self.bench, **overrides)

    def hook(self, cwd=None, session="s1", prompt="hi"):
        env = {k: v for k, v in os.environ.items() if k not in VALUES and k != "BENCH_PATH"}
        env["ENV_PROMPT_STATE"] = str(self.state)
        env["ENV_PROMPT_GH"] = self.gh
        env["GH_SSH_CMD"] = str(self.ssh)
        payload = json.dumps(
            {
                "cwd": str(cwd or self.repo),
                "session_id": session,
                "hook_event_name": "UserPromptSubmit",
                "prompt": prompt,
            }
        )
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], input=payload, capture_output=True, text=True, env=env
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout:
            return ""
        out = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "UserPromptSubmit")
        return out["additionalContext"]

    def test_failing_env_says_stop_and_names_the_failure_and_the_fix(self):
        self.write_env(SITE="other.local")
        text = self.hook()
        self.assertIn("SITE", text)
        self.assertIn("Do not change code", text)
        self.assertIn("sync-settings.py", text)

    def test_failing_env_is_stated_on_every_prompt(self):
        self.write_env(SITE="other.local")
        self.assertIn("SITE", self.hook())
        self.assertIn("SITE", self.hook())

    def test_missing_env_file_is_stated(self):
        (self.repo / ".env").unlink()
        self.assertIn(".env not found", self.hook())

    def make_tooling_repo(self, branch):
        repo = Path(self.tmp.name) / "tool"
        (repo / "scripts").mkdir(parents=True)
        (repo / "scripts" / "guard.py").write_text("")
        (repo / ".pre-commit-config.yaml").write_text(envfixture.PRE_COMMIT)
        (repo / "ai-coding.json").write_text(
            json.dumps({"type": "tooling", "base_branch": "master", "protected_branches": ["master"]})
        )
        envfixture.git(repo, "init", "-q")
        envfixture.write_gitignore(repo)
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n# pre-commit\n")
        hook.chmod(0o755)
        envfixture.git(repo, "symbolic-ref", "HEAD", "refs/heads/" + branch)
        return repo

    def test_tooling_repo_on_a_protected_branch_is_a_failure(self):
        text = self.hook(cwd=self.make_tooling_repo("master"))
        self.assertIn("Do not change code", text)
        self.assertIn("branch master is protected", text)

    def test_tooling_repo_with_good_branch_has_no_failure(self):
        text = self.hook(cwd=self.make_tooling_repo("docs/1-x"))
        self.assertNotIn("Do not change code", text)

    def test_tooling_repo_gets_no_env_file_hint(self):
        repo = self.make_tooling_repo("docs/1-x")
        (repo / ".env.example").write_text("SITE=x\n")  # in ai-coding this is the template for apps
        self.assertNotIn(".env differs", self.hook(cwd=repo))

    def test_home_assistant_repo_without_files_is_enforced(self):
        repo = self.make_tooling_repo("main")
        (repo / "ai-coding.json").write_text(
            json.dumps({"type": "home-assistant", "base_branch": "main", "protected_branches": ["main"]})
        )
        (repo / "scripts" / "guard.py").unlink()
        text = self.hook(cwd=repo)
        self.assertIn("Do not change code", text)
        self.assertIn("branch main is protected", text)

    def test_detached_head_is_no_failure_for_a_prompt(self):
        repo = self.make_tooling_repo("docs/1-x")
        envfixture.git(
            repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x"
        )
        envfixture.git(repo, "checkout", "-q", "--detach")
        self.assertNotIn("Do not change code", self.hook(cwd=repo))
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "check-env.py"), str(repo)],
            capture_output=True,
            text=True,
        )
        self.assertIn("(detached HEAD) has no issue number", result.stdout)

    def test_good_env_says_no_failure(self):
        self.assertNotIn("Do not change code", self.hook())

    def test_pre_commit_not_installed_is_a_failure_on_every_prompt(self):
        (self.repo / ".git" / "hooks" / "pre-commit").unlink()
        self.assertIn("pre-commit install", self.hook())
        self.assertIn("Do not change code", self.hook())

    def test_settings_drift_must_be_fixed_before_work(self):
        text = self.hook()
        self.assertIn("sync-settings.py", text)
        self.assertNotIn("Do not change code", text)
        self.assertIn("sync-settings.py", self.hook())

    def test_a_fix_first_line_tells_how_to_skip_it(self):
        text = self.hook()
        self.assertIn("AI_CODING_SKIP=sync-settings:", text)
        self.assertIn("to .env", text)

    def test_a_skipped_step_is_not_a_fix_first_line_and_is_announced_once(self):
        self.write_env(AI_CODING_SKIP="sync-settings:2999-01-01,sync-skills:2999-01-01,agent-docs:2999-01-01")
        (self.repo / "AGENTS.md").write_text("line\n" * 200)
        text = self.hook()
        self.assertNotIn("sync-settings.py", text)
        self.assertNotIn("AGENTS.md", text)
        self.assertIn("Skipped by AI_CODING_SKIP", text)
        self.assertIn("2999-01-01", text)
        self.assertNotIn("Skipped by AI_CODING_SKIP", self.hook())

    def test_an_expired_skip_does_not_skip(self):
        self.write_env(AI_CODING_SKIP="sync-settings:2000-01-01")
        self.assertIn("sync-settings.py", self.hook())

    def test_md_size_limits_are_checked(self):
        (self.repo / "AGENTS.md").write_text("line\n" * 200)
        self.assertIn("AGENTS.md", self.hook())

    def test_optional_hints_come_once_per_session(self):
        (self.repo / ".nvmrc").write_text("v1.0.0\n")
        self.write_env(NODE_VERSION="1.0")
        first = self.hook()
        self.assertIn("nvm install", first)
        self.assertNotIn("nvm install", self.hook())
        self.assertIn("nvm install", self.hook(session="s2"))

    def fake_ssh(self, output, code):
        out = Path(self.tmp.name) / "ssh.out"
        out.write_text(output + "\n")
        self.ssh.write_text("#!/bin/sh\ncat '%s' >&2\nexit %d\n" % (out, code))
        self.ssh.chmod(0o755)

    def test_github_ssh_not_set_up_gives_the_link_and_the_steps_once(self):
        self.fake_ssh("git@github.com: Permission denied (publickey).", 255)
        first = self.hook()
        self.assertIn("GitHub SSH", first)
        self.assertIn("https://docs.github.com/en/authentication/connecting-to-github-with-ssh", first)
        self.assertIn("gh auth login", first)
        self.assertIn("one step at a time", first)
        self.assertNotIn("GitHub SSH", self.hook())
        self.assertIn("GitHub SSH", self.hook(session="s2"))

    def test_github_ssh_that_works_says_nothing(self):
        self.assertNotIn("GitHub SSH", self.hook())

    def fake_gh(self, stderr, code, auto_delete="true", extensions="poi\tseachicken/gh-poi\tv1"):
        Path(self.gh).write_text(
            '#!/bin/sh\ncase "$*" in\n'
            "*--jq*) echo '%s';;\n"
            "*\"extension list\"*) printf '%s\\n';;\n"
            "*) echo '%s' >&2; exit %d;;\nesac\n" % (auto_delete, extensions, stderr, code)
        )
        Path(self.gh).chmod(0o755)

    def test_auto_delete_of_merged_branches_off_is_suggested(self):
        self.fake_gh("", 0, auto_delete="false")
        text = self.hook()
        self.assertIn("delete_branch_on_merge=true", text)
        self.assertIn("repos/owner/app", text)

    def test_gh_poi_missing_is_suggested(self):
        self.fake_gh("", 0, extensions="")
        self.assertIn("gh extension install seachicken/gh-poi", self.hook())

    def test_gh_poi_missing_is_suggested_in_a_repo_that_is_not_a_frappe_app(self):
        self.fake_gh("", 0, extensions="")
        (self.repo / "pkg" / "hooks.py").unlink()
        (self.repo / "ai-coding.json").unlink()  # the manifest type now declares the layer
        first = self.hook()
        self.assertIn("gh extension install seachicken/gh-poi", first)
        self.assertNotIn("ENV CHECK", first)
        self.assertEqual(self.hook(), "")

    def test_gh_poi_installed_in_a_repo_that_is_not_a_frappe_app_is_silent(self):
        self.fake_gh("", 0)
        (self.repo / "pkg" / "hooks.py").unlink()
        (self.repo / "ai-coding.json").unlink()  # the manifest type now declares the layer
        self.assertEqual(self.hook(), "")

    def fake_merged_pr(self, number):
        Path(self.gh).write_text(
            '#!/bin/sh\ncase "$*" in\n*"pr list"*) echo \'[{"number": %s}]\';;\n*"extension list"*) '
            "printf 'poi\\tseachicken/gh-poi\\tv1\\n';;\n*--jq*) echo true;;\n*) exit 0;;\nesac\n" % number
        )
        Path(self.gh).chmod(0o755)

    def test_merged_prompt_starts_after_merge_for_the_latest_merged_pr_once(self):
        self.fake_merged_pr(64)
        text = self.hook(prompt="merged pr.")
        self.assertIn("PR #64 is merged", text)
        self.assertIn("scripts/after-merge.py 64", text)
        self.assertNotIn("PR #64 is merged", self.hook(prompt="merged again"))

    def test_merged_prompt_asks_again_for_a_new_pr(self):
        self.fake_merged_pr(64)
        self.hook(prompt="merged")
        self.fake_merged_pr(65)
        self.assertIn("PR #65 is merged", self.hook(prompt="merged"))

    def test_prompt_without_merged_does_not_start_after_merge(self):
        self.fake_merged_pr(64)
        self.assertNotIn("after-merge.py", self.hook(prompt="please merge it later"))

    def test_merged_prompt_without_a_merged_pr_says_nothing(self):
        self.fake_gh("", 0)
        self.assertNotIn("after-merge.py", self.hook(prompt="merged"))

    def test_branch_cleanup_set_up_says_nothing(self):
        self.fake_gh("", 0)
        text = self.hook()
        self.assertNotIn("delete_branch_on_merge", text)
        self.assertNotIn("gh-poi", text)

    def test_branch_that_github_does_not_protect_is_suggested(self):
        self.fake_gh('{"message":"Branch not protected"}', 1)
        text = self.hook()
        self.assertIn("version-13 is not protected on GitHub", text)
        self.assertIn("version-13-hotfix is not protected on GitHub", text)

    def test_protected_branch_on_github_is_not_suggested(self):
        self.fake_gh("", 0)
        self.assertNotIn("not protected on GitHub", self.hook())

    def test_gh_error_other_than_not_protected_is_not_suggested(self):
        self.fake_gh("HTTP 401", 1)
        self.assertNotIn("not protected on GitHub", self.hook())

    def test_missing_manifest_prints_the_setup_steps(self):
        (self.repo / "ai-coding.json").unlink()
        text = self.hook()
        self.assertIn("Set up this app", text)
        self.assertIn("env-sync.py", text)
        self.assertIn("sync-settings.py", text)
        self.assertIn("docs/developer/env-check.md", text)

    def test_missing_env_prints_the_setup_steps(self):
        (self.repo / ".env").unlink()
        self.assertIn("Set up this app", self.hook())

    def test_not_a_frappe_app_is_silent(self):
        (self.repo / "pkg" / "hooks.py").unlink()
        (self.repo / "ai-coding.json").unlink()  # the manifest type now declares the layer
        self.assertEqual(self.hook(), "")

    def test_outside_a_repo_is_silent(self):
        self.assertEqual(self.hook(cwd=self.tmp.name), "")

    def test_bad_input_fails_open(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], input="not json", capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
