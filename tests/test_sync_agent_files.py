import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sync-agent-files.py"


def run(root, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root), *args], capture_output=True, text=True
    )


class SyncAgentFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "AGENTS.md").write_text("# Rules\n\n- Be brief.\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_writes_import_adapters(self):
        self.assertEqual(run(self.root).returncode, 0)
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "@AGENTS.md\n")
        self.assertEqual((self.root / "GEMINI.md").read_text(), "@AGENTS.md\n")

    def test_writes_copy_adapter_with_header(self):
        run(self.root)
        text = (self.root / ".continue" / "rules" / "agents.md").read_text()
        self.assertIn("Generated from AGENTS.md", text)
        self.assertTrue(text.endswith("# Rules\n\n- Be brief.\n"))

    def test_second_run_changes_nothing(self):
        run(self.root)
        result = run(self.root)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_check_passes_when_in_sync(self):
        run(self.root)
        self.assertEqual(run(self.root, "--check").returncode, 0)

    def test_check_fails_on_stale_adapter(self):
        run(self.root)
        (self.root / "AGENTS.md").write_text("# Rules\n\n- Changed.\n")
        result = run(self.root, "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn(".continue/rules/agents.md", result.stdout)

    def test_check_does_not_write(self):
        result = run(self.root, "--check")
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.root / "CLAUDE.md").exists())

    def test_fails_without_agents_md(self):
        (self.root / "AGENTS.md").unlink()
        result = run(self.root)
        self.assertEqual(result.returncode, 2)
        self.assertIn("AGENTS.md", result.stderr)


if __name__ == "__main__":
    unittest.main()
