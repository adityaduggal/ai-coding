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
SCRIPT = ROOT / "scripts" / "guard.py"


class EnvGateTest(unittest.TestCase):
    """Edits in a frappe-app are denied until check-env.py passes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bench, self.repo = envfixture.build(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write_env(self, **overrides):
        envfixture.write_env(self.repo, self.bench, **overrides)

    def edit(self, path):
        env = {k: v for k, v in os.environ.items() if k not in VALUES and k != "BENCH_PATH"}
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--check-edit", str(path), "--cwd", str(self.repo)],
            capture_output=True,
            text=True,
            env=env,
        )

    def test_no_env_file_denies_code_edits(self):
        (self.repo / ".env").unlink()
        result = self.edit(self.repo / "pkg" / "a.py")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("env-check", result.stdout)
        self.assertIn(".env", result.stdout)

    def test_failing_env_shows_the_failure_line(self):
        self.write_env(SITE="other.local")
        result = self.edit(self.repo / "pkg" / "a.py")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("SITE", result.stdout)

    def test_good_env_allows_edits(self):
        result = self.edit(self.repo / "pkg" / "a.py")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_env_files_stay_editable_so_the_user_can_fix_them(self):
        (self.repo / ".env").unlink()
        self.assertEqual(self.edit(self.repo / ".env").returncode, 0)
        self.assertEqual(self.edit(self.repo / ".env.example").returncode, 0)

    def test_paths_outside_the_repo_are_not_gated(self):
        self.assertEqual(self.edit(Path(self.tmp.name) / "notes.md").returncode, 0)

    def test_work_on_a_protected_branch_denies_edits(self):
        envfixture.git(self.repo, "checkout", "-q", "-b", "version-13-hotfix")
        result = self.edit(self.repo / "pkg" / "a.py")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("protected", result.stdout)

    def test_repo_without_hooks_py_is_not_gated(self):
        (self.repo / "pkg" / "hooks.py").unlink()
        (self.repo / "ai-coding.json").unlink()  # the manifest type now declares the layer
        self.assertEqual(self.edit(self.repo / "pkg" / "a.py").returncode, 0)


if __name__ == "__main__":
    unittest.main()
