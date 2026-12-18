import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("apply_precommit", ROOT / "scripts" / "apply-precommit.py")
apply = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apply)

PYPROJECT = '[build-system]\nrequires = ["flit"]\n\n[tool.black]\nline-length = 99\n\n[tool.isort]\nindent = "\\t"\n\n[tool.ruff]\nline-length = 1\n'


def make_app(tmp, major="13"):
    app = Path(tmp)
    (app / ".env").write_text(f"FRAPPE_MAJOR={major}\nBASE_BRANCH=version-13\n")
    (app / "pyproject.toml").write_text(PYPROJECT)
    return app


class ApplyPrecommitTest(unittest.TestCase):
    def run_main(self, app, *extra):
        return apply.main([str(app), *extra])

    def test_second_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = make_app(tmp)
            self.assertEqual(self.run_main(app), 0)
            first = {n: (app / n).read_text() for n in apply.build(app)}
            self.run_main(app)
            self.assertEqual(first, {n: (app / n).read_text() for n in first})
            self.assertEqual(self.run_main(app, "--check"), 0)

    def test_check_finds_a_hand_edit_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = make_app(tmp)
            self.run_main(app)
            (app / ".editorconfig").write_text("edited\n")
            self.assertEqual(self.run_main(app, "--check"), 1)
            self.assertEqual((app / ".editorconfig").read_text(), "edited\n")

    def test_frappe_only_values_are_gone(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = apply.build(make_app(tmp))[".pre-commit-config.yaml"]
            for bad in ("frappe.*", "island-tests", "ci:", "additional_dependencies", "studio/", "'develop'"):
                self.assertNotIn(bad, text)
            self.assertIn("'version-13'", text)
            self.assertIn("python: python3.12", text)
            self.assertIn("id: gitleaks", text)
            self.assertIn("commitlint", text)

    def test_exclude_regex_has_no_empty_alternative(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = apply.build(make_app(tmp))[".pre-commit-config.yaml"]
            self.assertNotIn("|\n            )$", text)

    def test_overlay_does_not_repeat_a_base_ignore(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = apply.build(make_app(tmp))["pyproject.toml"]
            self.assertEqual(text.count('"UP030"'), 1)

    def test_ruff_gets_the_overlay_and_other_sections_stay(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = apply.build(make_app(tmp))["pyproject.toml"]
            self.assertIn('target-version = "py38"', text)
            self.assertIn('"UP007"', text)
            self.assertIn("[build-system]", text)
            self.assertNotIn("line-length = 1\n", text)

    def test_black_and_isort_sections_are_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = apply.build(make_app(tmp))["pyproject.toml"]
            self.assertNotIn("[tool.black]", text)
            self.assertNotIn("[tool.isort]", text)

    def test_flake8_file_is_removed_and_check_reports_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = make_app(tmp)
            (app / ".flake8").write_text("[flake8]\nmax-line-length = 200\n")
            self.assertEqual(self.run_main(app, "--check"), 1)
            self.assertTrue((app / ".flake8").exists())
            self.assertEqual(self.run_main(app), 0)
            self.assertFalse((app / ".flake8").exists())
            self.assertEqual(self.run_main(app, "--check"), 0)

    def test_no_overlay_keeps_the_base_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = apply.build(make_app(tmp, major="16"))
            self.assertIn('target-version = "py314"', files["pyproject.toml"])
            self.assertNotIn("default_language_version", files[".pre-commit-config.yaml"])

    def test_missing_env_value_exits(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text("FRAPPE_MAJOR=13\n")
            with self.assertRaises(SystemExit):
                apply.main([tmp])


class IndentHookTest(unittest.TestCase):
    """The ruff-format hook is replaced by indent-format, pinned to an ai-coding commit."""

    PIN = "a" * 40

    def config(self, app, pin=PIN):
        return apply.build(app, pin=pin)[".pre-commit-config.yaml"]

    def test_ruff_format_is_replaced_by_the_pinned_indent_format_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = self.config(make_app(tmp))
        self.assertNotIn("ruff-format", text)
        self.assertIn("id: indent-format", text)
        self.assertIn("repo: https://github.com/adityaduggal/ai-coding\n    rev: " + self.PIN, text)
        self.assertIn("id: ruff\n", text)

    def test_without_a_pin_ruff_format_stays(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = self.config(make_app(tmp), pin=None)
        self.assertIn("ruff-format", text)
        self.assertNotIn("indent-format", text)

    def test_an_existing_pin_in_the_app_is_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = make_app(tmp)
            (app / ".pre-commit-config.yaml").write_text(
                "repos:\n  - repo: https://github.com/adityaduggal/ai-coding\n    rev: "
                + "b" * 40
                + "\n    hooks:\n      - id: indent-format\n"
            )
            text = apply.build(app)[".pre-commit-config.yaml"]
        self.assertIn("rev: " + "b" * 40, text)
        self.assertNotIn("rev: " + self.PIN, text)

    def test_e101_is_no_longer_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = apply.build(make_app(tmp), pin=self.PIN)["pyproject.toml"]
        self.assertNotIn('"E101"', text)
        self.assertIn('"W191"', text)


if __name__ == "__main__":
    unittest.main()
