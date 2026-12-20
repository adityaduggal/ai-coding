import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "agent-docs-lint.py"


def run(root, *args):
    return subprocess.run([sys.executable, str(SCRIPT), str(root), *args], capture_output=True, text=True)


class AgentDocsLintTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, lines):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        pointer = "rules/gh-workflow.md\n" if rel == "AGENTS.md" else "x\n"
        path.write_text(pointer + "x\n" * (lines - 1))

    def write_agents(self, text):
        (self.root / "AGENTS.md").write_text(text)

    def test_agents_md_without_gh_workflow_pointer_fails(self):
        self.write_agents("Shared rules: rules/frappe-rules.md\n")
        result = run(self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("rules/gh-workflow.md", result.stdout)

    def test_agents_md_with_gh_workflow_pointer_passes(self):
        self.write_agents("Workflow: rules/gh-workflow.md\n")
        self.assertEqual(run(self.root).returncode, 0)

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
        self.write_agents("rules/gh-workflow.md\n")
        self.assertEqual(run(self.root, "--max-chars", "20").returncode, 1)
        self.assertEqual(run(self.root, "--max-chars", "21").returncode, 0)

    def test_skill_over_cap_fails_in_each_skills_dir(self):
        for skills_dir in (".claude/skills", ".agents/skills", "skills"):
            with self.subTest(skills_dir=skills_dir):
                self.write(f"{skills_dir}/demo/SKILL.md", 501)
                self.assertEqual(run(self.root).returncode, 1)
                (self.root / skills_dir / "demo" / "SKILL.md").unlink()

    def test_skill_cap_is_configurable(self):
        self.write("skills/demo/SKILL.md", 20)
        self.assertEqual(run(self.root, "--max-skill-lines", "10").returncode, 1)


class SkillRulesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def skill(self, folder="demo", name=None, description="Use when you test.", body="text\n", raw=None):
        path = self.root / "skills" / folder
        path.mkdir(parents=True, exist_ok=True)
        front = raw if raw is not None else f"description: {description}\n"
        (path / "SKILL.md").write_text(f"---\nname: {name or folder}\n{front}---\n\n{body}")
        return path

    def assert_fails(self, text):
        result = run(self.root)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(text, result.stdout)

    def assert_passes(self):
        result = run(self.root)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_good_skill_passes(self):
        path = self.skill(body="See [more](references/more.md#part).\n")
        (path / "references").mkdir()
        (path / "references" / "more.md").write_text("x\n")
        self.assert_passes()

    def test_multi_line_and_quoted_descriptions_pass(self):
        for raw in (
            "description: >-\n  Builds things.\n  Use when you build.\n",
            "description: >\n  Use this skill whenever you build.\n",
            'description: "Use when you build: things."\n',
            "description: Builds things.\n  Use when you build.\n",
        ):
            with self.subTest(raw=raw):
                self.skill(raw=raw)
                self.assert_passes()

    def test_over_500_lines_fails(self):
        self.skill(body="x\n" * 500)
        self.assert_fails("cap is 500")

    def test_bad_name_fails(self):
        for name in ("Demo", "de_mo", "a" * 65):
            with self.subTest(name=name):
                path = self.skill(folder=name)
                self.assert_fails("name")
                (path / "SKILL.md").unlink()

    def test_name_that_differs_from_folder_fails(self):
        self.skill(folder="demo", name="other")
        self.assert_fails("folder")

    def test_missing_description_fails(self):
        self.skill(raw="")
        self.assert_fails("description")

    def test_description_over_1024_characters_fails(self):
        self.skill(raw="description: >-\n  Use when " + "a" * 1016 + "\n")
        self.assert_fails("1025 characters")

    def test_description_of_1024_characters_passes(self):
        self.skill(raw="description: >-\n  Use when " + "a" * 1015 + "\n")
        self.assert_passes()

    def test_description_without_trigger_fails(self):
        self.skill(description="Builds things.")
        self.assert_fails("Use when")

    def test_local_path_fails(self):
        for text in ("/home/someone/x", "C:\\Users\\x"):
            with self.subTest(text=text):
                self.skill(body=text + "\n")
                self.assert_fails("local path")

    def test_version_in_name_fails(self):
        for name in ("rigpl-v13", "frappe-16", "v2-tools", "app-version-13"):
            with self.subTest(name=name):
                path = self.skill(folder=name)
                self.assert_fails("version")
                (path / "SKILL.md").unlink()

    def test_digits_that_are_not_a_version_pass(self):
        self.skill(folder="s3-oauth2")
        self.assert_passes()

    def test_broken_reference_link_fails(self):
        for link in ("references/none.md", "./references/none.md"):
            with self.subTest(link=link):
                self.skill(body=f"See [more]({link}).\n")
                self.assert_fails("none.md")

    def test_symlinked_skill_is_skipped(self):
        external = self.root / "store" / "demo"
        external.mkdir(parents=True)
        (external / "SKILL.md").write_text("no frontmatter\n")
        (self.root / "skills").mkdir()
        (self.root / "skills" / "demo").symlink_to(external)
        result = run(self.root)
        self.assertEqual(result.stdout.strip(), "agent-docs-lint: OK")

    def test_same_folder_is_reported_once(self):
        self.skill(description="Builds things.")
        for parent in (".claude", ".agents"):
            (self.root / parent).mkdir()
            (self.root / parent / "skills").symlink_to(self.root / "skills")
        result = run(self.root)
        self.assertEqual(result.stdout.count("Use when"), 1, result.stdout)

    def test_stray_hyphens_in_name_fail(self):
        for name in ("-demo", "demo-", "de--mo"):
            with self.subTest(name=name):
                path = self.skill(folder=name)
                self.assert_fails("must be")
                (path / "SKILL.md").unlink()

    def test_framework_version_in_name_fails(self):
        for name in ("frappe15", "erpnext-15-tools", "frappe-15-app"):
            with self.subTest(name=name):
                path = self.skill(folder=name)
                self.assert_fails("version")
                (path / "SKILL.md").unlink()

    def test_ipv6_and_oauth2_pass(self):
        for name in ("ipv6", "oauth2", "ipv6-setup"):
            with self.subTest(name=name):
                self.skill(folder=name)
                self.assert_passes()

    def test_vendored_skill_only_warns(self):
        path = self.skill(description="Builds things.")
        (path / "SOURCE.md").write_text("upstream\n")
        result = run(self.root)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("warning", result.stdout)
        self.assertIn("Use when", result.stdout)


if __name__ == "__main__":
    unittest.main()
