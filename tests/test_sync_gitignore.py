import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "sync-gitignore.py"


def run(repo, *extra):
    return subprocess.run(["python3", str(SCRIPT), str(repo), *extra], capture_output=True, text=True)


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


class SyncGitignoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q")

    def tearDown(self):
        self.tmp.cleanup()

    def test_adds_block_and_keeps_other_lines(self):
        (self.repo / ".gitignore").write_text("node_modules/\n")
        self.assertEqual(run(self.repo).returncode, 0)
        text = (self.repo / ".gitignore").read_text()
        self.assertTrue(text.startswith("node_modules/\n"))
        for line in (".env", ".env.*", "!.env.example", "*.pem"):
            self.assertIn(line, text.splitlines())

    def test_second_run_changes_nothing_and_check_passes(self):
        run(self.repo)
        first = (self.repo / ".gitignore").read_text()
        run(self.repo)
        self.assertEqual((self.repo / ".gitignore").read_text(), first)
        self.assertEqual(run(self.repo, "--check").returncode, 0)

    def test_check_fails_without_block_and_writes_nothing(self):
        result = run(self.repo, "--check")
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.repo / ".gitignore").exists())

    def test_stale_block_is_replaced_and_lines_after_it_stay(self):
        run(self.repo)
        path = self.repo / ".gitignore"
        path.write_text(path.read_text().replace("*.bak", "*.old") + "dist/\n")
        self.assertEqual(run(self.repo, "--check").returncode, 1)
        run(self.repo)
        self.assertNotIn("*.old", path.read_text())
        self.assertIn("dist/", path.read_text().splitlines())

    def test_tracked_secret_file_fails_but_env_example_passes(self):
        run(self.repo)
        (self.repo / ".env.example").write_text("A=x\n")
        (self.repo / ".env").write_text("A=1\n")
        git(self.repo, "add", "-f", ".env", ".env.example")
        result = run(self.repo, "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("git rm --cached .env", result.stdout)
        self.assertNotIn(".env.example", result.stdout)


HA_LINES = ["secrets.yaml", "*.tar", ".storage/", "client_secret*.json", "credentials.json", "ha/inventory/"]


class HomeAssistantGitignoreTest(unittest.TestCase):
    """The home-assistant block holds the files that leak the house (#176)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q")

    def tearDown(self):
        self.tmp.cleanup()

    def set_type(self, kind):
        (self.repo / "ai-coding.json").write_text('{"type": "%s"}' % kind)

    def test_home_assistant_repo_gets_the_extra_lines(self):
        self.set_type("home-assistant")
        run(self.repo)
        lines = (self.repo / ".gitignore").read_text().splitlines()
        for line in [".env", *HA_LINES]:
            self.assertIn(line, lines)

    def test_other_types_do_not_get_them(self):
        self.set_type("frappe-app")
        run(self.repo)
        lines = (self.repo / ".gitignore").read_text().splitlines()
        for line in HA_LINES:
            self.assertNotIn(line, lines)

    def test_second_run_changes_nothing(self):
        self.set_type("home-assistant")
        run(self.repo)
        first = (self.repo / ".gitignore").read_text()
        run(self.repo)
        self.assertEqual((self.repo / ".gitignore").read_text(), first)
        self.assertEqual(run(self.repo, "--check").returncode, 0)

    def test_a_block_without_the_extra_lines_is_stale(self):
        run(self.repo)  # no type yet: the base block
        self.set_type("home-assistant")
        self.assertEqual(run(self.repo, "--check").returncode, 1)

    def test_tracked_backup_secrets_and_credentials_fail(self):
        self.set_type("home-assistant")
        run(self.repo)
        names = (
            "secrets.yaml",
            "backup.tar",
            "client_secret_123.json",
            "ha/inventory/states.json",
            ".storage/auth",
        )
        for name in names:
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n")
            git(self.repo, "add", "-f", name)
        out = run(self.repo, "--check").stdout
        for name in names:
            self.assertIn("git rm --cached %s" % name, out)
