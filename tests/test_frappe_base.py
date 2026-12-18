import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "standards" / "frappe" / "base"
spec = importlib.util.spec_from_file_location(
    "update_frappe_base", ROOT / "scripts" / "update-frappe-base.py"
)
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)

SHA = "a" * 40
PYPROJECT = """[project]
name = "frappe"

[tool.ruff]
line-length = 110

[tool.ruff.lint]
select = ["F"]

[tool.other]
x = 1

[tool.ruff.format]
indent-style = "tab"
"""


class FakeFrappe:
    def get_file(self, sha, path):
        return PYPROJECT if path == "pyproject.toml" else f"content of {path}\n"

    def get_date(self, sha):
        return "2026-12-09"


class UpdaterTest(unittest.TestCase):
    def test_ruff_sections_are_extracted(self):
        text = updater.extract_ruff(PYPROJECT)
        self.assertIn("[tool.ruff.lint]", text)
        self.assertIn("[tool.ruff.format]", text)
        self.assertNotIn("[tool.other]", text)
        self.assertNotIn("[project]", text)

    def test_update_writes_files_and_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            updater.update(Path(tmp), SHA, FakeFrappe())
            names = {p.name for p in Path(tmp).iterdir()}
            self.assertEqual(
                names, {".pre-commit-config.yaml", "ruff.toml", ".editorconfig", ".eslintrc", "SOURCE.md"}
            )
            self.assertEqual(updater.verify(Path(tmp)), [])

    def test_verify_finds_a_hand_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            updater.update(Path(tmp), SHA, FakeFrappe())
            (Path(tmp) / ".editorconfig").write_text("changed\n")
            self.assertEqual(len(updater.verify(Path(tmp))), 1)

    def test_a_branch_name_is_not_a_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                updater.update(Path(tmp), "version-16", FakeFrappe())


class CommittedBaseTest(unittest.TestCase):
    def test_hashes_match(self):
        self.assertEqual(updater.verify(BASE), [])

    def test_source_names_a_full_commit_sha(self):
        self.assertRegex((BASE / "SOURCE.md").read_text(), r"(?m)^commit: [0-9a-f]{40}$")

    def test_config_lists_the_five_repos(self):
        text = (BASE / ".pre-commit-config.yaml").read_text()
        for repo in (
            "pre-commit-hooks",
            "ruff-pre-commit",
            "mirrors-prettier",
            "mirrors-eslint",
            "commitlint-pre-commit-hook",
        ):
            self.assertIn(f"/{repo}", text)

    def test_ruff_keeps_tab_indent(self):
        self.assertIn('indent-style = "tab"', (BASE / "ruff.toml").read_text())
