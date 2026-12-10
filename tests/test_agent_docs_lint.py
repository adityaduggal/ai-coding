import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "agent-docs-lint.py"


def run(root, *args):
	return subprocess.run(
		[sys.executable, str(SCRIPT), str(root), *args], capture_output=True, text=True
	)


class AgentDocsLintTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.root = Path(self.tmp.name)

	def tearDown(self):
		self.tmp.cleanup()

	def write(self, rel, lines):
		path = self.root / rel
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text("x\n" * lines)

	def test_empty_repo_passes(self):
		self.assertEqual(run(self.root).returncode, 0)

	def test_agents_md_within_cap_passes(self):
		self.write("AGENTS.md", 80)
		self.assertEqual(run(self.root).returncode, 0)

	def test_agents_md_over_line_cap_fails(self):
		self.write("AGENTS.md", 81)
		result = run(self.root)
		self.assertEqual(result.returncode, 1)
		self.assertIn("AGENTS.md", result.stdout)

	def test_claude_md_over_line_cap_fails(self):
		self.write("CLAUDE.md", 81)
		self.assertEqual(run(self.root).returncode, 1)

	def test_max_chars_applies_to_agents_md(self):
		self.write("AGENTS.md", 10)
		self.assertEqual(run(self.root, "--max-chars", "19").returncode, 1)
		self.assertEqual(run(self.root, "--max-chars", "20").returncode, 0)

	def test_skill_over_cap_fails_in_each_skills_dir(self):
		for skills_dir in (".claude/skills", ".agents/skills", "skills"):
			with self.subTest(skills_dir=skills_dir):
				self.write(f"{skills_dir}/demo/SKILL.md", 501)
				self.assertEqual(run(self.root).returncode, 1)
				(self.root / skills_dir / "demo" / "SKILL.md").unlink()

	def test_skill_cap_is_configurable(self):
		self.write("skills/demo/SKILL.md", 20)
		self.assertEqual(run(self.root, "--max-skill-lines", "10").returncode, 1)


if __name__ == "__main__":
	unittest.main()
