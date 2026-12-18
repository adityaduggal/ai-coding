import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "indent-format.py"
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import indent_format  # noqa: E402

TAB_FILE = "def f( a ):\n\tif a:\n\t\treturn   a\n\treturn 0\n"
SPACE_FILE = "def f( a ):\n    if a:\n        return   a\n    return 0\n"
TAB_FORMATTED = "def f(a):\n\tif a:\n\t\treturn a\n\treturn 0\n"
SPACE_FORMATTED = "def f(a):\n    if a:\n        return a\n    return 0\n"
MIXED_FILE = "def f(a):\n\tif a:\n        return a\n"


@unittest.skipUnless(indent_format.find_ruff(), "ruff is not installed")
class IndentFormatTest(unittest.TestCase):
    """One indent style for each file, never mixed (docs/specs/indent-style.md)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def manifest(self, **values):
        (self.repo / "ai-coding.json").write_text(json.dumps(values))

    def write(self, name, text):
        (self.repo / name).write_text(text)

    def read(self, name):
        return (self.repo / name).read_text()

    def run_hook(self, *names):
        return indent_format.main(list(names), self.repo)

    def test_detect_style(self):
        self.assertEqual(indent_format.detect_style(TAB_FILE), ("tab", None))
        self.assertEqual(indent_format.detect_style(SPACE_FILE), ("space", None))
        self.assertEqual(indent_format.detect_style("x = 1\n"), (None, None))
        self.assertEqual(indent_format.detect_style(MIXED_FILE)[0], "mixed")

    def test_spaces_inside_a_docstring_or_a_continuation_do_not_make_a_tab_file_mixed(self):
        text = 'def f(a):\n\t"""Doc.\n\n    Indented text.\n\t"""\n\treturn g(a,\n\t         a)\n'
        self.assertEqual(indent_format.detect_style(text)[0], "tab")

    def test_per_file_keeps_the_style_of_each_file(self):
        self.manifest(type="frappe-app", indent="per-file")
        self.write("a.py", TAB_FILE)
        self.write("b.py", SPACE_FILE)
        self.assertEqual(self.run_hook("a.py", "b.py"), 0)
        self.assertEqual(self.read("a.py"), TAB_FORMATTED)
        self.assertEqual(self.read("b.py"), SPACE_FORMATTED)

    def test_per_file_gives_a_file_without_indent_the_tab_style(self):
        self.manifest(type="frappe-app", indent="per-file")
        self.write("a.py", "x   = 1\n")
        self.assertEqual(self.run_hook("a.py"), 0)
        self.assertEqual(self.read("a.py"), "x = 1\n")
        # A new file that then gets an indent is formatted as tabs.
        self.write("b.py", "def f():\n  return   1\n")
        self.assertEqual(indent_format.detect_style(self.read("b.py"))[0], "space")

    def test_a_mixed_file_fails_and_is_not_changed(self):
        self.manifest(type="frappe-app", indent="per-file")
        self.write("a.py", MIXED_FILE)
        self.assertEqual(self.run_hook("a.py"), 1)
        self.assertEqual(self.read("a.py"), MIXED_FILE)

    def test_the_mixed_message_names_the_file_and_both_lines(self):
        self.manifest(type="frappe-app", indent="tab")
        self.write("a.py", MIXED_FILE)
        messages = indent_format.check_mixed("a.py", MIXED_FILE)
        self.assertEqual(len(messages), 1)
        self.assertIn("a.py", messages[0])
        self.assertIn("tab on line 2", messages[0])
        self.assertIn("spaces on line 3", messages[0])

    def test_space_mode_converts_a_tab_file(self):
        self.manifest(type="frappe-app", indent="space")
        self.write("a.py", TAB_FILE)
        self.assertEqual(self.run_hook("a.py"), 0)
        self.assertEqual(self.read("a.py"), SPACE_FORMATTED)

    def test_tab_mode_converts_a_space_file(self):
        self.manifest(type="frappe-app", indent="tab")
        self.write("a.py", SPACE_FILE)
        self.assertEqual(self.run_hook("a.py"), 0)
        self.assertEqual(self.read("a.py"), TAB_FORMATTED)

    def test_default_mode_follows_the_repo_type(self):
        self.manifest(type="frappe-app")
        self.assertEqual(indent_format.load_mode(self.repo), "per-file")
        self.manifest(type="tooling")
        self.assertEqual(indent_format.load_mode(self.repo), "space")
        (self.repo / "ai-coding.json").unlink()
        self.assertEqual(indent_format.load_mode(self.repo), "space")

    def test_an_unknown_mode_fails(self):
        self.manifest(type="frappe-app", indent="both")
        self.write("a.py", TAB_FILE)
        self.assertEqual(self.run_hook("a.py"), 1)
        self.assertEqual(self.read("a.py"), TAB_FILE)

    def test_the_manifest_is_found_from_a_subfolder(self):
        self.manifest(type="frappe-app", indent="space")
        (self.repo / "pkg").mkdir()
        self.write("pkg/a.py", TAB_FILE)
        self.assertEqual(indent_format.main(["a.py"], self.repo / "pkg"), 0)
        self.assertEqual(self.read("pkg/a.py"), SPACE_FORMATTED)

    def test_a_syntax_error_is_left_to_ruff(self):
        self.manifest(type="frappe-app", indent="per-file")
        self.write("a.py", "def f(:\n\treturn 1\n")
        self.assertEqual(self.run_hook("a.py"), 1)

    def test_the_command_line_script_exit_codes(self):
        self.manifest(type="tooling", indent="space")
        self.write("a.py", TAB_FILE)
        self.write("m.py", MIXED_FILE)
        ok = subprocess.run(
            [sys.executable, str(SCRIPT), "a.py"], cwd=self.repo, capture_output=True, text=True
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        bad = subprocess.run(
            [sys.executable, str(SCRIPT), "m.py"], cwd=self.repo, capture_output=True, text=True
        )
        self.assertEqual(bad.returncode, 1)
        self.assertIn("m.py", bad.stdout + bad.stderr)


class WithoutRuffTest(unittest.TestCase):
    def test_missing_ruff_fails_with_the_fix(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.py").write_text("x = 1\n")
            original = indent_format.find_ruff
            indent_format.find_ruff = lambda: None
            try:
                self.assertEqual(indent_format.main(["a.py"], Path(tmp)), 1)
            finally:
                indent_format.find_ruff = original


if __name__ == "__main__":
    unittest.main()
