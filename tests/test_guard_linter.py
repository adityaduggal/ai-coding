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


class LinterGateTest(unittest.TestCase):
    """A file may be edited only when the repo defines a linter for its type."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bench, self.repo = envfixture.build(self.tmp.name)
        envfixture.write_env(
            self.repo, self.bench, AI_CODING_SKIP="sync-settings:2999-01-01"
        )  # settings drift

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, name):
        env = {k: v for k, v in os.environ.items() if k not in VALUES and k != "BENCH_PATH"}
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--check-edit", str(self.repo / name), "--cwd", str(self.repo)],
            capture_output=True,
            text=True,
            env=env,
        )

    def assert_allowed(self, name):
        result = self.edit(name)
        self.assertEqual(result.returncode, 0, name + " " + result.stdout)

    def assert_denied(self, name, word="linter"):
        result = self.edit(name)
        self.assertEqual(result.returncode, 2, name + " " + result.stdout)
        self.assertIn(word, result.stdout)

    def test_files_with_a_defined_linter_are_editable(self):
        for name in ("pkg/a.py", "pkg/public/a.js", "pkg/a.json"):
            self.assert_allowed(name)

    def test_markdown_is_covered_by_the_md_size_lint(self):
        self.assert_allowed("README.md")

    def test_file_type_without_a_linter_is_denied_and_says_what_to_add(self):
        self.assert_denied("pkg/run.sh")
        self.assertIn("pre-commit", self.edit("pkg/run.sh").stdout)

    def test_css_and_ts_are_covered_by_prettier(self):
        for name in ("pkg/public/a.css", "pkg/public/a.ts"):
            self.assert_allowed(name)

    def test_html_needs_a_jinja_aware_linter_not_prettier(self):
        self.assert_denied("pkg/templates/a.html", "djlint")
        (self.repo / ".pre-commit-config.yaml").write_text(envfixture.pre_commit_config("djlint-jinja"))
        self.assert_allowed("pkg/templates/a.html")

    def test_ts_is_denied_without_prettier_or_eslint(self):
        (self.repo / ".pre-commit-config.yaml").write_text(envfixture.pre_commit_config("ruff"))
        self.assert_denied("pkg/public/a.ts")

    def test_file_without_an_extension_is_denied(self):
        self.assert_denied("pkg/Makefile")

    def test_python_is_denied_when_ruff_is_not_in_the_pre_commit_config(self):
        (self.repo / ".pre-commit-config.yaml").write_text(envfixture.pre_commit_config("eslint"))
        self.assert_denied("pkg/a.py")
        self.assertIn("ruff", self.edit("pkg/a.py").stdout)

    def test_missing_pre_commit_config_denies(self):
        (self.repo / ".pre-commit-config.yaml").unlink()
        self.assert_denied("pkg/a.py")

    def test_hook_id_must_match_whole_word(self):
        (self.repo / ".pre-commit-config.yaml").write_text(envfixture.pre_commit_config("ruff-format"))
        self.assert_denied("pkg/a.py")

    def test_exempt_files_are_editable(self):
        for name in (
            ".env",
            ".env.example",
            ".gitignore",
            ".nvmrc",
            "requirements.txt",
            "requirements-dev.txt",
            "LICENSE",
            ".eslintrc",
            ".eslintrc.json",
            ".prettierrc",
            "eslint.config.js",
        ):
            self.assert_allowed(name)

    def test_paths_outside_the_repo_are_not_gated(self):
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--check-edit",
                str(Path(self.tmp.name) / "x.html"),
                "--cwd",
                str(self.repo),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
