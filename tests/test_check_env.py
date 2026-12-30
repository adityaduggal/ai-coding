import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import envfixture  # noqa: E402
from envfixture import MANIFEST, VALUES, git  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check-env.py"


class CheckEnvTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bench, self.repo = envfixture.build(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write_env(self, **overrides):
        envfixture.write_env(self.repo, self.bench, **overrides)

    def write_manifest(self, **overrides):
        (self.repo / "ai-coding.json").write_text(json.dumps({**MANIFEST, **overrides}))

    def fake_pre_commit(self, body):
        """Put a fake `pre-commit` first on PATH. Returns the env for a run."""
        fake = Path(self.tmp.name) / "fakebin"
        fake.mkdir(exist_ok=True)
        (fake / "pre-commit").write_text("#!/bin/sh\n" + body)
        (fake / "pre-commit").chmod(0o755)
        env = {k: v for k, v in os.environ.items() if k not in VALUES and k != "BENCH_PATH"}
        env["PATH"] = str(fake) + os.pathsep + env["PATH"]
        return env

    def run_check(self, *args, gh="false"):
        env = {k: v for k, v in os.environ.items() if k not in VALUES and k != "BENCH_PATH"}
        env["CHECK_ENV_GH"] = gh
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo), *args], capture_output=True, text=True, env=env
        )

    def fake_gh(self, issues):
        fake = Path(self.tmp.name) / "fake-gh"
        fake.write_text("#!/bin/sh\ncat <<'END'\n%s\nEND\n" % json.dumps(issues))
        fake.chmod(0o755)
        return str(fake)

    def test_names_the_open_issues_without_a_priority_label_and_still_passes(self):
        gh = self.fake_gh([{"number": 4, "labels": []}, {"number": 5, "labels": [{"name": "priority:P2"}]}])
        result = self.run_check(gh=gh)
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)
        self.assertIn("without a priority label: #4 ", result.stderr)
        self.assertNotIn("#5", result.stderr)

    def test_no_issues_flag_and_a_missing_gh_say_nothing(self):
        gh = self.fake_gh([{"number": 4, "labels": []}])
        for result in (self.run_check("--no-issues", gh=gh), self.run_check(gh="/no/such/gh")):
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def assert_one_failure(self, word):
        result = self.run_check()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        lines = result.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertIn(word, lines[0])

    def test_good_env_prints_nothing(self):
        result = self.run_check()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    # .env and the real environment

    def test_missing_env_file_names_the_template(self):
        (self.repo / ".env").unlink()
        self.assert_one_failure(".env.example")

    def test_missing_example_file_is_one_clear_failure(self):
        (self.repo / ".env.example").unlink()
        self.assert_one_failure("env-sync.py")

    def test_variable_missing_from_env(self):
        (self.repo / ".env").write_text((self.repo / ".env").read_text().replace("GIT_REMOTE=upstream\n", ""))
        self.assert_one_failure("GIT_REMOTE")

    def test_required_variables_do_not_depend_on_the_example(self):
        (self.repo / ".env.example").write_text("SITE=x\n")
        (self.repo / ".env").write_text("SITE=dev.local\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("BENCH_PATH", result.stdout)

    def test_empty_variable(self):
        self.write_env(NODE_VERSION="")
        self.assert_one_failure("NODE_VERSION")

    def test_wrong_bench_path(self):
        self.write_env(BENCH_PATH=str(self.bench / "nope"))
        self.assert_one_failure("BENCH_PATH")

    def test_wrong_site(self):
        self.write_env(SITE="other.local")
        self.assert_one_failure("SITE")

    def test_wrong_frappe_major(self):
        self.write_env(FRAPPE_MAJOR="14")
        self.assert_one_failure("FRAPPE_MAJOR")

    def test_wrong_python_version(self):
        self.write_env(PYTHON_VERSION="3.10")
        self.assert_one_failure("PYTHON_VERSION")

    def test_wrong_node_version(self):
        self.write_env(NODE_VERSION="16.0")
        self.assert_one_failure("NODE_VERSION")

    def test_missing_nvmrc(self):
        (self.repo / ".nvmrc").unlink()
        self.assert_one_failure(".nvmrc")

    def test_wrong_base_branch_not_in_remote(self):
        self.write_env(BASE_BRANCH="version-99")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("BASE_BRANCH", result.stdout)

    def test_base_branch_not_an_ancestor_of_the_work_branch(self):
        git(self.repo, "checkout", "-q", "--orphan", "feat/2-other")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "unrelated")
        self.assert_one_failure("BASE_BRANCH")

    def test_wrong_gh_repo(self):
        self.write_env(GH_REPO="someone/else")
        self.assert_one_failure("GH_REPO")

    def test_wrong_git_remote(self):
        self.write_env(GIT_REMOTE="origin")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("GIT_REMOTE", result.stdout)

    # repo policy: ai-coding.json

    def test_missing_manifest_says_how_to_create_it(self):
        (self.repo / "ai-coding.json").unlink()
        self.assert_one_failure("ai-coding.json")

    def test_manifest_that_is_not_json(self):
        (self.repo / "ai-coding.json").write_text("{")
        self.assert_one_failure("ai-coding.json")

    def test_manifest_without_protected_branches(self):
        self.write_manifest(protected_branches=[])
        self.assert_one_failure("protected_branches")

    def test_manifest_indent_must_be_a_known_mode(self):
        self.write_manifest(indent="both")
        self.assert_one_failure("indent")
        for mode in ("tab", "space", "per-file"):
            self.write_manifest(indent=mode)
            self.assertEqual(self.run_check().returncode, 0, mode)

    def test_env_base_branch_must_match_the_manifest(self):
        self.write_manifest(base_branch="version-14")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("BASE_BRANCH", result.stdout)
        self.assertIn("version-14", result.stdout)

    def test_work_on_a_protected_branch_is_a_failure(self):
        git(self.repo, "checkout", "-q", "-b", "version-13-hotfix")
        self.assert_one_failure("protected")

    def test_protected_branches_accept_patterns(self):
        self.write_manifest(protected_branches=["version-*"])
        git(self.repo, "checkout", "-q", "-b", "version-99")
        self.assert_one_failure("protected")

    def test_branch_without_an_issue_number_says_make_an_issue_first(self):
        git(self.repo, "checkout", "-q", "-b", "feat/no-number")
        self.assert_one_failure("gh issue")

    def test_branch_with_a_wrong_type_fails(self):
        git(self.repo, "checkout", "-q", "-b", "wip/5-x")
        self.assert_one_failure("gh issue")

    # pre-commit is enforced

    def test_missing_pre_commit_config(self):
        (self.repo / ".pre-commit-config.yaml").unlink()
        self.assert_one_failure(".pre-commit-config.yaml")

    def test_pre_commit_hook_not_installed(self):
        (self.repo / ".git" / "hooks" / "pre-commit").unlink()
        self.assert_one_failure("pre-commit install")

    def test_hooks_path_blocks_pre_commit_install(self):
        (self.repo / ".git" / "hooks" / "pre-commit").unlink()
        git(self.repo, "config", "core.hooksPath", ".githooks")
        self.assert_one_failure("git config --local --unset-all core.hooksPath")

    # commitlint must run

    def test_commitlint_hook_that_crashes_is_a_failure(self):
        config = self.repo / ".pre-commit-config.yaml"
        config.write_text(config.read_text() + "      - id: commitlint\n")
        fake = Path(self.tmp.name) / "fakebin"
        fake.mkdir()
        (fake / "pre-commit").write_text("#!/bin/sh\necho 'Error: Cannot find package x'\nexit 1\n")
        (fake / "pre-commit").chmod(0o755)
        env = {k: v for k, v in os.environ.items() if k not in VALUES and k != "BENCH_PATH"}
        env["PATH"] = str(fake) + os.pathsep + env["PATH"]
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True, env=env
        )
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("commitlint: the hook fails", result.stdout)
        self.assertIn("Cannot find package x", result.stdout)

    # linters must be installed and work

    def test_linter_hooks_that_cannot_be_installed_are_a_failure(self):
        env = self.fake_pre_commit("echo 'An error has occurred: InvalidConfigError'\nexit 1\n")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True, env=env
        )
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("linters: pre-commit install-hooks fails", result.stdout)
        self.assertIn("InvalidConfigError", result.stdout)

    def test_no_linter_hooks_in_the_config_is_not_checked(self):
        (self.repo / ".pre-commit-config.yaml").write_text("repos: []\n")
        envfixture.write_gitignore(self.repo)
        env = self.fake_pre_commit("exit 1\n")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True, env=env
        )
        self.assertEqual(result.stdout, "")

    # requirements for prod and dev

    def test_manifest_without_requirements(self):
        manifest = dict(MANIFEST)
        del manifest["requirements"]
        (self.repo / "ai-coding.json").write_text(json.dumps(manifest))
        self.assert_one_failure("requirements")

    def test_missing_dev_requirements_file(self):
        (self.repo / "requirements-dev.txt").unlink()
        self.assert_one_failure("requirements-dev.txt")

    def test_missing_prod_requirements_file(self):
        (self.repo / "requirements.txt").unlink()
        self.assert_one_failure("requirements.txt")


class ToolingRepoTest(unittest.TestCase):
    """A repo of type tooling (ai-coding itself) has policy checks and no bench or .env."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        for args in (("init", "-q"), ("config", "user.email", "t@example.com"), ("config", "user.name", "t")):
            git(self.repo, *args)
        envfixture.write_gitignore(self.repo)
        (self.repo / "ai-coding.json").write_text(
            json.dumps({"type": "tooling", "base_branch": "master", "protected_branches": ["master"]})
        )
        (self.repo / ".pre-commit-config.yaml").write_text("repos: []\n")
        hook = self.repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\n")
        hook.chmod(0o755)
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "init")
        git(self.repo, "checkout", "-q", "-b", "docs/3-x")

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self):
        return subprocess.run([sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True)

    def test_good_tooling_repo_prints_nothing_without_env(self):
        result = self.run_check()
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_work_on_master_fails(self):
        git(self.repo, "checkout", "-q", "-B", "master")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("protected", result.stdout)


class ExtraRemoteTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q")
        self.git("remote", "add", "origin", "git@github.com:o/r.git")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)

    def lines(self, allowed=None):
        code = (
            "import importlib.util, json, sys\n"
            "spec = importlib.util.spec_from_file_location('c', sys.argv[1])\n"
            "c = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(c)\n"
            "print(json.dumps(c.check_extra_remotes(json.loads(sys.argv[2]), sys.argv[3])))\n"
        )
        manifest = json.dumps({"base_branch": "master", "allowed_remotes": allowed or {}})
        script = Path(__file__).resolve().parent.parent / "scripts" / "check-env.py"
        done = subprocess.run(
            [sys.executable, "-c", code, str(script), manifest, str(self.repo)],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(done.stdout)

    def test_only_the_remote_of_the_repo_passes(self):
        self.assertEqual(self.lines(), [])
        self.git("remote", "add", "extra", "https://github.com/x/r.git")
        self.assertIn("remote extra: not expected", self.lines()[0])

    def test_gh_poi_gets_a_warning_without_origin(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); import poi; print(poi.warning(sys.argv[2]))"
        lib = str(Path(__file__).resolve().parent.parent / "scripts" / "lib")
        command = [sys.executable, "-c", code, lib, str(self.repo)]
        run = lambda: subprocess.run(command, capture_output=True, text=True, check=True).stdout
        self.git("remote", "add", "extra", "https://github.com/x/r.git")
        self.assertEqual(run().strip(), "None")
        self.git("remote", "rename", "origin", "upstream")
        self.assertIn("2 remotes and no origin", run())

    def test_an_allowed_remote_is_read_only_over_https(self):
        self.git("remote", "add", "extra", "git@github.com:x/r.git")
        found = self.lines({"extra": "source"})
        self.assertEqual(len(found), 2, found)
        self.git("remote", "set-url", "extra", "https://github.com/x/r.git")
        self.git("remote", "set-url", "--push", "extra", "DISABLED")
        self.assertEqual(self.lines({"extra": "source"}), [])


class HomeAssistantRepoTest(ToolingRepoTest):
    """Type home-assistant: the common checks and the .env checks, no requirements, no bench."""

    def setUp(self):
        super().setUp()
        (self.repo / "ai-coding.json").write_text(
            json.dumps({"type": "home-assistant", "base_branch": "main", "protected_branches": ["main"]})
        )
        envfixture.write_gitignore(self.repo, "home-assistant")

    def test_a_repo_without_env_fails(self):
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn(".env not found", result.stdout)

    def test_good_tooling_repo_prints_nothing_without_env(self):
        pass  # a home-assistant repo needs .env: see test_good_ha_env_prints_nothing

    def test_work_on_master_fails(self):
        git(self.repo, "checkout", "-q", "-B", "main")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("protected", result.stdout)

    def test_missing_pre_commit_config_fails(self):
        (self.repo / ".pre-commit-config.yaml").unlink()
        self.assertIn(".pre-commit-config.yaml not found", self.run_check().stdout)

    # .env of a home-assistant repo (#175)

    HA_NAMES = ["HA_URL", "HA_TOKEN_READ", "HA_TOKEN_ADMIN", "HA_BACKUP_KEY", "GDRIVE_CLIENT_ID"]

    def write_ha_env(self, example=None, **values):
        git(self.repo, "remote", "add", "upstream", "git@github.com:owner/app.git")
        git(self.repo, "update-ref", "refs/remotes/upstream/main", "HEAD")
        names = self.HA_NAMES + ["GH_REPO", "GIT_REMOTE", "BASE_BRANCH"] if example is None else example
        (self.repo / ".env.example").write_text("".join("%s=\n" % name for name in names))
        base = {
            "GH_REPO": "owner/app",
            "GIT_REMOTE": "upstream",
            "BASE_BRANCH": "main",
            "HA_TOKEN_READ": "tok",
        }
        (self.repo / ".env").write_text("".join("%s=%s\n" % item for item in {**base, **values}.items()))

    def test_env_with_a_public_ha_url_fails_with_one_line(self):
        self.write_ha_env(HA_URL="http://8.8.8.8:8123")
        self.assertEqual(self.run_check().stdout.strip(), "HA_URL: 8.8.8.8 is not a LAN address")

    def test_env_without_the_read_token_names_it(self):
        self.write_ha_env(HA_URL="http://127.0.0.1:9", HA_TOKEN_READ="")
        self.assertIn("missing or empty in .env: HA_TOKEN_READ", self.run_check().stdout)

    def test_env_example_must_name_the_optional_variables(self):
        self.write_ha_env(
            example=["HA_URL", "HA_TOKEN_READ", "GH_REPO", "GIT_REMOTE", "BASE_BRANCH"],
            HA_URL="http://8.8.8.8",
        )
        out = self.run_check().stdout
        self.assertIn(".env.example: add HA_TOKEN_ADMIN, HA_BACKUP_KEY, GDRIVE_*", out)

    def test_a_wrong_token_fails_and_the_output_has_no_token(self):
        self.write_ha_env(HA_URL="http://127.0.0.1:9", HA_TOKEN_READ="supersecrettoken")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("supersecrettoken", result.stdout + result.stderr)

    def test_good_ha_env_prints_nothing(self):
        server = HTTPServer(
            ("127.0.0.1", 0),
            type(
                "H",
                (BaseHTTPRequestHandler,),
                {
                    "do_GET": lambda s: (s.send_response(200), s.end_headers()),
                    "log_message": lambda *a: None,
                },
            ),
        )
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.write_ha_env(HA_URL="http://127.0.0.1:%d" % server.server_port)
        result = self.run_check()
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stdout)


if __name__ == "__main__":
    unittest.main()
