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
SCRIPT = ROOT / "scripts" / "guard.py"


class EnvGateTest(unittest.TestCase):
    """Edits in a frappe-app are denied until check-env.py passes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bench, self.repo = envfixture.build(self.tmp.name)
        self.write_env(AI_CODING_SKIP="sync-settings:2999-01-01")  # the fixture repo has settings drift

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

    def test_settings_drift_denies_edits_and_names_the_fix_and_the_skip(self):
        self.write_env()
        result = self.edit(self.repo / "pkg" / "a.py")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("sync-settings.py", result.stdout)
        self.assertIn("AI_CODING_SKIP=sync-settings:", result.stdout)

    def test_a_skip_in_env_allows_edits_until_its_date(self):
        self.write_env(AI_CODING_SKIP="sync-settings:2999-01-01")
        self.assertEqual(self.edit(self.repo / "pkg" / "a.py").returncode, 0)
        self.write_env(AI_CODING_SKIP="sync-settings:2000-01-01")
        self.assertEqual(self.edit(self.repo / "pkg" / "a.py").returncode, 2)

    def test_the_agent_cannot_set_the_skip(self):
        for tool, tool_input in (
            (
                "Write",
                {
                    "file_path": str(self.repo / ".env"),
                    "content": "AI_CODING_SKIP=sync-settings:2999-01-01\n",
                },
            ),
            (
                "Edit",
                {"file_path": str(self.repo / ".env"), "old_string": "a", "new_string": "AI_CODING_SKIP=x"},
            ),
            ("Bash", {"command": "echo AI_CODING_SKIP=sync-settings:2999-01-01 >> .env"}),
        ):
            with self.subTest(tool=tool):
                out = self.hook(tool, tool_input)
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny", out)
                self.assertIn("skip-agent-", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_other_env_edits_are_not_denied_by_the_skip_rule(self):
        out = self.hook("Write", {"file_path": str(self.repo / ".env"), "content": "SITE=dev.local\n"})
        self.assertEqual(out, {})

    def hook(self, tool, tool_input):
        payload = {"tool_name": tool, "tool_input": tool_input, "cwd": str(self.repo), "session_id": "s"}
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], input=json.dumps(payload), capture_output=True, text=True
        )
        return json.loads(result.stdout) if result.stdout else {}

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
