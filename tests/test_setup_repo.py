import http.server
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import envfixture  # noqa: E402
from envfixture import VALUES, git  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SETUP = ROOT / "scripts" / "setup-repo.py"
SYNC = ROOT / "scripts" / "env-sync.py"
GUARD = ROOT / "scripts" / "guard.py"


class FakeHomeAssistant(http.server.BaseHTTPRequestHandler):
    """Answers 200 to GET /api/ for any token."""

    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


class SetupRepoTest(unittest.TestCase):
    """One command takes an empty app repo to a clean check-env.py (issue #118)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.bench, _ = envfixture.build(base / "fixture")
        self.repo = base / "fresh"
        (self.repo / "pkg").mkdir(parents=True)
        (self.repo / "pkg" / "hooks.py").write_text("")
        (self.repo / "requirements.txt").write_text("frappe\n")
        git(self.repo, "init", "-q")
        for args in (
            ("config", "user.email", "t@example.com"),
            ("config", "user.name", "t"),
            ("remote", "add", "upstream", "git@github.com:owner/app.git"),
        ):
            git(self.repo, *args)
        git(self.repo, "checkout", "-q", "-b", "version-13")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "init")
        git(self.repo, "update-ref", "refs/remotes/upstream/version-13", "HEAD")
        git(self.repo, "checkout", "-q", "-b", "feat/1-x")

    def tearDown(self):
        self.tmp.cleanup()

    def env(self):
        env = {k: v for k, v in os.environ.items() if k not in VALUES}
        env["BENCH_PATH"] = str(self.bench)
        env["NVM_DIR"] = str(Path(self.tmp.name) / "no-nvm")  # never run the real nvm
        return env

    def run_script(self, script, *args):
        return subprocess.run(
            [sys.executable, str(script), *map(str, args)], capture_output=True, text=True, env=self.env()
        )

    def test_init_takes_site_and_writes_nvmrc(self):
        result = self.run_script(SYNC, self.repo, "--init", "--site", "dev-rb-v12")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("SITE=dev-rb-v12\n", (self.repo / ".env.example").read_text())
        self.assertEqual((self.repo / ".nvmrc").read_text(), "14.21\n")

    def test_init_without_site_says_so(self):
        result = self.run_script(SYNC, self.repo, "--init")
        self.assertIn("SITE not given", result.stdout)
        self.assertIn("SITE=dev-rigpl-v12\n", (self.repo / ".env.example").read_text())

    @unittest.skipUnless(shutil.which("pre-commit"), "pre-commit is not installed")
    def test_from_empty_to_a_clean_check_env(self):
        result = self.run_script(SETUP, self.repo, "--site", "dev.local")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("check-env.py is clean", result.stdout)
        for name in ("ai-coding.json", ".env", ".nvmrc", "requirements-dev.txt", ".pre-commit-config.yaml"):
            self.assertTrue((self.repo / name).exists(), name)
        again = self.run_script(SETUP, self.repo, "--site", "dev.local")
        self.assertEqual(again.returncode, 0, again.stdout)
        self.assertNotIn("created", again.stdout)

    def make_ha_repo(self):
        repo = self.repo.parent / "ha"
        repo.mkdir()
        git(repo, "init", "-q")
        for args in (
            ("config", "user.email", "t@example.com"),
            ("config", "user.name", "t"),
            ("remote", "add", "origin", "git@github.com:owner/ha.git"),
        ):
            git(repo, *args)
        (repo / ".pre-commit-config.yaml").write_text("repos: []\n")
        git(repo, "checkout", "-q", "-b", "main")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "init")
        git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(repo, "checkout", "-q", "-b", "feat/1-x")
        return repo

    def test_home_assistant_init_files_and_env(self):
        repo = self.make_ha_repo()
        setup = self.load_setup()
        with unittest.mock.patch.dict(os.environ, {}, clear=False):
            setup.init_files(repo, "home-assistant", None)
        self.assertTrue((repo / "ai-coding.json").is_file())
        self.assertTrue((repo / ".env.example").is_file())
        self.assertFalse((repo / ".nvmrc").exists())
        self.assertEqual(setup.init_files(repo, "home-assistant", None), [])
        setup.make_env(repo)
        self.assertIn("GH_REPO=owner/ha", (repo / ".env").read_text())

    @unittest.skipUnless(shutil.which("pre-commit"), "pre-commit is not installed")
    def test_home_assistant_from_empty_to_a_clean_check_env(self):
        repo = self.make_ha_repo()
        server = http.server.HTTPServer(("127.0.0.1", 0), FakeHomeAssistant)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        values = {"HA_URL": "http://127.0.0.1:%d" % server.server_port, "HA_TOKEN_READ": "test-token"}
        with unittest.mock.patch.dict(os.environ, values):  # the process env wins over .env
            result = self.run_script(SETUP, repo, "--type", "home-assistant")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("check-env.py is clean", result.stdout)
        self.assertFalse((repo / "requirements-dev.txt").exists())
        self.assertFalse((repo / ".nvmrc").exists())

    def test_home_assistant_lint_files_are_copied_and_never_overwritten(self):
        repo = self.make_ha_repo()
        setup = self.load_setup()
        lines = setup.copy_ha_lint(repo)
        self.assertEqual(
            sorted(l.split(" from ")[0] for l in lines), ["created .yamllint", "created commitlint.config.js"]
        )
        self.assertEqual((repo / ".pre-commit-config.yaml").read_text(), "repos: []\n")  # kept
        self.assertIn("yamllint", (repo / ".yamllint").read_text() + "yamllint")
        self.assertEqual(setup.copy_ha_lint(repo), [])

    def test_home_assistant_lint_config_is_written_when_the_repo_has_none(self):
        repo = self.make_ha_repo()
        (repo / ".pre-commit-config.yaml").unlink()
        setup = self.load_setup()
        setup.copy_ha_lint(repo)
        self.assertIn("id: yamllint", (repo / ".pre-commit-config.yaml").read_text())

    def test_home_assistant_callers_are_pinned_and_never_overwritten(self):
        repo = self.make_ha_repo()
        setup = self.load_setup()
        with unittest.mock.patch.object(setup, "pin_sha", return_value="b" * 40):
            lines = setup.copy_ha_workflows(repo)
            again = setup.copy_ha_workflows(repo)
        flow = repo / ".github" / "workflows"
        self.assertEqual(len(lines), 2)
        self.assertIn("pre-commit-reusable.yml@" + "b" * 40, (flow / "pre-commit.yml").read_text())
        self.assertIn("ha-check-config-reusable.yml@" + "b" * 40, (flow / "check-config.yml").read_text())
        self.assertEqual(again, [])

    def test_home_assistant_callers_without_a_pin_say_why(self):
        repo = self.make_ha_repo()
        setup = self.load_setup()
        with unittest.mock.patch.object(setup, "pin_sha", return_value=None):
            lines = setup.copy_ha_workflows(repo)
        self.assertEqual(len(lines), 2)
        self.assertIn("check-config workflow not written", lines[1])
        self.assertFalse((repo / ".github").exists())

    def test_eslintrc_gets_the_app_namespace_global(self):
        repo = self.repo.parent / "rigpl-erpnext"
        repo.mkdir()
        spec = importlib.util.spec_from_file_location("setup_repo", SETUP)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.copy_lint_config(repo)
        eslintrc = (repo / ".eslintrc").read_text()
        self.assertIn('"globals": {\n\t\t"rigpl_erpnext": true,\n\t\t"frappe": true', eslintrc)
        self.assertEqual(eslintrc.count("rigpl_erpnext"), 1)

    def test_ruff_goes_to_pyproject_with_the_version_overlay(self):
        spec = importlib.util.spec_from_file_location("setup_repo", SETUP)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        (self.repo / ".env").write_text("FRAPPE_MAJOR=13\n")
        pyproject = self.repo / "pyproject.toml"
        pyproject.write_text('[build-system]\nrequires = ["flit"]\n')
        with unittest.mock.patch.dict(os.environ, {}, clear=True):
            module.copy_lint_config(self.repo)
        text = pyproject.read_text()
        self.assertFalse((self.repo / "ruff.toml").exists())
        self.assertIn('[build-system]\nrequires = ["flit"]\n\n[tool.ruff]\n', text)
        self.assertIn('target-version = "py38"', text)

        own = "[tool.ruff]\nline-length = 1\n"
        pyproject.write_text(own)
        module.copy_lint_config(self.repo)
        self.assertEqual(pyproject.read_text(), own)

    def test_installs_the_nvmrc_node_version_once(self):
        nvm = Path(self.tmp.name) / "nvm"
        nvm.mkdir()
        # fake nvm: `which` succeeds after `install` ran
        (nvm / "nvm.sh").write_text(
            'nvm() { if [ "$1" = which ]; then [ -f "$NVM_DIR/done" ]; else touch "$NVM_DIR/done"; fi; }\n'
        )
        (self.repo / ".nvmrc").write_text("14.21\n")
        spec = importlib.util.spec_from_file_location("setup_repo", SETUP)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with unittest.mock.patch.dict(os.environ, {"NVM_DIR": str(nvm)}):
            self.assertEqual(module.install_node(self.repo), ["installed node 14.21 (.nvmrc)"])
            self.assertEqual(module.install_node(self.repo), [])

    def test_without_nvm_setup_says_so(self):
        (self.repo / ".nvmrc").write_text("14.21\n")
        spec = importlib.util.spec_from_file_location("setup_repo", SETUP)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with unittest.mock.patch.dict(os.environ, {"NVM_DIR": str(Path(self.tmp.name) / "no-nvm")}):
            self.assertIn("nvm is not installed", module.install_node(self.repo)[0])

    def load_setup(self):
        spec = importlib.util.spec_from_file_location("setup_repo", SETUP)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_caller_workflow_gets_the_pinned_commit(self):
        setup = self.load_setup()
        with unittest.mock.patch.object(setup, "pin_sha", return_value="a" * 40):
            lines = setup.copy_workflow(self.repo)
        text = (self.repo / ".github" / "workflows" / "pre-commit.yml").read_text()
        self.assertIn("adityaduggal/ai-coding/.github/workflows/pre-commit-reusable.yml@" + "a" * 40, text)
        self.assertNotIn("@PIN@", text)
        self.assertIn("pre-commit:", text)
        self.assertEqual(len(lines), 1)

    def test_an_existing_caller_workflow_is_left_alone(self):
        setup = self.load_setup()
        path = self.repo / ".github" / "workflows" / "pre-commit.yml"
        path.parent.mkdir(parents=True)
        path.write_text("mine\n")
        with unittest.mock.patch.object(setup, "pin_sha", return_value="a" * 40):
            self.assertEqual(setup.copy_workflow(self.repo), [])
        self.assertEqual(path.read_text(), "mine\n")

    def test_without_a_pin_nothing_is_written_and_it_says_why(self):
        setup = self.load_setup()
        with unittest.mock.patch.object(setup, "pin_sha", return_value=None):
            lines = setup.copy_workflow(self.repo)
        self.assertFalse((self.repo / ".github" / "workflows" / "pre-commit.yml").exists())
        self.assertIn("pre-commit workflow not written", lines[0])

    def test_the_pin_is_a_default_branch_commit_that_has_the_reusable_workflow(self):
        setup = self.load_setup()
        root = Path(self.tmp.name) / "tooling"
        root.mkdir()
        git(root, "init", "-q")
        git(root, "config", "user.email", "t@example.com")
        git(root, "config", "user.name", "t")
        (root / "a").write_text("")
        git(root, "add", ".")
        git(root, "commit", "-q", "-m", "init")
        git(root, "update-ref", "refs/remotes/origin/master", "HEAD")
        self.assertIsNone(setup.pin_sha(root))
        (root / ".github" / "workflows").mkdir(parents=True)
        (root / ".github" / "workflows" / "pre-commit-reusable.yml").write_text("")
        git(root, "add", ".")
        git(root, "commit", "-q", "-m", "workflow")
        git(root, "update-ref", "refs/remotes/origin/master", "HEAD")
        head = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip()
        self.assertEqual(setup.pin_sha(root), head)

    def test_guard_allows_setup_files_and_names_the_command(self):
        def guard(path):
            return subprocess.run(
                [sys.executable, str(GUARD), "--check-edit", str(self.repo / path), "--cwd", str(self.repo)],
                capture_output=True,
                text=True,
                env=self.env(),
            )

        for name in (".nvmrc", ".pre-commit-config.yaml", "requirements-dev.txt", "ai-coding.json"):
            self.assertEqual(guard(name).returncode, 0, name)
        denied = guard("pkg/a.py")
        self.assertEqual(denied.returncode, 2, denied.stdout)
        self.assertIn("setup-repo.py", denied.stdout)


if __name__ == "__main__":
    unittest.main()
