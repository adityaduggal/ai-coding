import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "env-sync.py"
EXAMPLE = "SITE=dev.local\nFRAPPE_MAJOR=13\nBASE_BRANCH=version-13\n"


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class EnvSyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/version-14")

    def tearDown(self):
        self.tmp.cleanup()

    def run_sync(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.repo), *args], capture_output=True, text=True
        )

    def test_creates_env_from_the_example_and_ignores_it(self):
        (self.repo / ".env.example").write_text(EXAMPLE)
        result = self.run_sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.repo / ".env").read_text(), EXAMPLE)
        self.assertIn(".env", (self.repo / ".gitignore").read_text().splitlines())
        self.assertIn("created", result.stdout)

    def test_adds_only_missing_keys_and_keeps_own_values(self):
        (self.repo / ".env.example").write_text(EXAMPLE)
        (self.repo / ".env").write_text("SITE=mine.local\n")
        (self.repo / ".gitignore").write_text(".env\n")
        result = self.run_sync()
        self.assertEqual(result.returncode, 0)
        lines = (self.repo / ".env").read_text().splitlines()
        self.assertEqual(lines, ["SITE=mine.local", "FRAPPE_MAJOR=13", "BASE_BRANCH=version-13"])
        self.assertIn("FRAPPE_MAJOR", result.stdout)
        self.assertNotIn("SITE", result.stdout)

    def test_reports_extra_keys_and_keeps_them(self):
        (self.repo / ".env.example").write_text(EXAMPLE)
        (self.repo / ".env").write_text(EXAMPLE + "OLD_KEY=1\n")
        result = self.run_sync()
        self.assertIn("OLD_KEY", result.stdout)
        self.assertIn("OLD_KEY=1", (self.repo / ".env").read_text())

    def test_the_skip_variable_is_not_an_extra_key(self):
        (self.repo / ".env.example").write_text(EXAMPLE)
        (self.repo / ".env").write_text(EXAMPLE + "AI_CODING_SKIP=sync-settings:2999-01-01\n")
        self.assertNotIn("AI_CODING_SKIP", self.run_sync().stdout)

    def test_in_sync_prints_nothing(self):
        (self.repo / ".env.example").write_text(EXAMPLE)
        (self.repo / ".env").write_text(EXAMPLE)
        (self.repo / ".gitignore").write_text(".env\n")
        result = self.run_sync()
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_check_changes_nothing_and_exits_1_on_drift(self):
        (self.repo / ".env.example").write_text(EXAMPLE)
        result = self.run_sync("--check")
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.repo / ".env").exists())
        self.assertFalse((self.repo / ".gitignore").exists())

    def test_missing_example_is_an_error(self):
        result = self.run_sync()
        self.assertEqual(result.returncode, 1)
        self.assertIn("--init", result.stdout)

    def test_init_writes_the_example_from_the_repo(self):
        git(self.repo, "remote", "add", "origin", "git@github.com:owner/other.git")
        git(self.repo, "remote", "add", "upstream", "https://github.com/owner/app.git")
        result = self.run_sync("--init")
        self.assertEqual(result.returncode, 0, result.stderr)
        values = dict(line.split("=", 1) for line in (self.repo / ".env.example").read_text().splitlines())
        self.assertEqual(values["GH_REPO"], "owner/app")
        self.assertEqual(values["GIT_REMOTE"], "upstream")
        self.assertEqual(values["BASE_BRANCH"], "version-14")
        self.assertEqual(values["FRAPPE_MAJOR"], "14")
        self.assertEqual(
            set(values),
            {
                "BENCH_PATH",
                "SITE",
                "FRAPPE_MAJOR",
                "PYTHON_VERSION",
                "NODE_VERSION",
                "GH_REPO",
                "GIT_REMOTE",
                "BASE_BRANCH",
            },
        )

    def test_init_writes_the_manifest(self):
        git(self.repo, "remote", "add", "upstream", "https://github.com/owner/app.git")
        self.run_sync("--init")
        manifest = json.loads((self.repo / "ai-coding.json").read_text())
        self.assertEqual(manifest["type"], "frappe-app")
        self.assertEqual(manifest["base_branch"], "version-14")
        self.assertEqual(manifest["protected_branches"], ["version-14", "version-14-hotfix"])
        self.assertEqual(
            manifest["requirements"], {"prod": "requirements.txt", "dev": "requirements-dev.txt"}
        )
        self.assertEqual(manifest["parked_branches"], {})

    def test_init_keeps_existing_files_and_writes_the_missing_one(self):
        (self.repo / ".env.example").write_text(EXAMPLE)
        result = self.run_sync("--init")
        self.assertEqual(result.returncode, 0)
        self.assertEqual((self.repo / ".env.example").read_text(), EXAMPLE)
        self.assertTrue((self.repo / "ai-coding.json").is_file())

    def test_init_with_all_files_present_is_an_error(self):
        (self.repo / ".env.example").write_text(EXAMPLE)
        (self.repo / ".nvmrc").write_text("14.21\n")
        (self.repo / "ai-coding.json").write_text("{}")
        result = self.run_sync("--init")
        self.assertEqual(result.returncode, 1)
        self.assertEqual((self.repo / "ai-coding.json").read_text(), "{}")

    def test_init_tooling_writes_only_the_manifest(self):
        result = self.run_sync("--init", "--type", "tooling")
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((self.repo / "ai-coding.json").read_text())
        self.assertEqual(manifest["type"], "tooling")
        self.assertNotIn("requirements", manifest)
        self.assertFalse((self.repo / ".env.example").exists())

    def test_init_home_assistant_writes_manifest_and_the_ha_example(self):
        git(self.repo, "remote", "add", "origin", "git@github.com:owner/ha.git")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/feat/1-x")
        result = self.run_sync("--init", "--type", "home-assistant")
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((self.repo / "ai-coding.json").read_text())
        self.assertEqual(manifest["type"], "home-assistant")
        self.assertEqual(manifest["base_branch"], "main")
        self.assertEqual(manifest["protected_branches"], ["main"])
        self.assertNotIn("requirements", manifest)
        example = (self.repo / ".env.example").read_text()
        for line in (
            "HA_URL=http://homeassistant.local:8123",
            "HA_TOKEN_READ=",
            "HA_TOKEN_ADMIN=",
            "HA_BACKUP_KEY=",
            "GDRIVE_CLIENT_ID=",
            "GH_REPO=owner/ha",
            "GIT_REMOTE=origin",
            "BASE_BRANCH=main",
        ):
            self.assertIn(line + "\n", example)
        for secret in (
            "HA_TOKEN_READ",
            "HA_TOKEN_ADMIN",
            "HA_BACKUP_KEY",
            "GDRIVE_CLIENT_SECRET",
            "GDRIVE_REFRESH_TOKEN",
        ):
            self.assertIn(secret + "=\n", example)  # names only, never a value
        self.assertFalse((self.repo / ".nvmrc").exists())


if __name__ == "__main__":
    unittest.main()
