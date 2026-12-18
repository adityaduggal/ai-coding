import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"


class NewSkillTest(unittest.TestCase):
    """A new SKILL.md asks first: search for an existing skill, prefer more stars."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, path):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--check-edit", str(path), "--cwd", str(self.repo)],
            capture_output=True,
            text=True,
        )

    def test_new_skill_file_asks_and_names_the_search_script(self):
        result = self.edit(self.repo / "skills" / "new-one" / "SKILL.md")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("find-existing.py", result.stdout)
        self.assertIn("stars", result.stdout)

    def test_new_skill_in_a_claude_skills_folder_asks_too(self):
        self.assertEqual(self.edit(self.repo / ".claude" / "skills" / "x" / "SKILL.md").returncode, 1)

    def test_editing_an_existing_skill_does_not_ask_the_new_skill_question(self):
        skill = self.repo / "skills" / "old" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("x\n")
        result = self.edit(skill)
        self.assertIn("skill-guidelines", result.stdout)
        self.assertNotIn("new-skill", result.stdout)

    def test_other_new_files_are_allowed(self):
        self.assertEqual(self.edit(self.repo / "docs" / "skills.md").returncode, 0)
        self.assertEqual(self.edit(self.repo / "scripts" / "x.py").returncode, 0)


if __name__ == "__main__":
    unittest.main()
