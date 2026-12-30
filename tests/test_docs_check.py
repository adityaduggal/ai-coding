import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "docs-check.py"
MB = 1024 * 1024


class DocsCheckTest(unittest.TestCase):
    """scripts/docs-check.py: the asset sizes and the docs required rule."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name)
        self.git("init", "-q")
        self.write("README.md", "# A\n")
        self.commit()
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null"]
        done = subprocess.run(
            ["git", *identity, *args], cwd=self.repo, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def write(self, name, content="x"):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")

    def check(self, *args):
        done = subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=self.repo, capture_output=True, text=True
        )
        return done.returncode, done.stdout

    def test_assets_at_the_limit_pass(self):
        self.write("docs/assets/user/a.png", b"0" * (2 * MB))
        self.write("docs/assets/user/a.gif", b"0" * (5 * MB))
        self.assertEqual(self.check(), (0, ""))

    def test_an_image_over_2_mb_fails(self):
        self.write("docs/assets/user/a.png", b"0" * (2 * MB + 1))
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("docs/assets/user/a.png", out)

    def test_a_gif_over_5_mb_fails(self):
        self.write("docs/assets/user/a.gif", b"0" * (5 * MB + 1))
        self.assertEqual(self.check()[0], 1)

    def test_app_code_without_docs_fails(self):
        self.write("app/api.py")
        self.commit()
        code, out = self.check("--base", self.base)
        self.assertEqual(code, 1)
        self.assertIn("no-docs-needed", out)

    def test_app_code_with_docs_passes(self):
        self.write("app/api.py")
        self.write("app/docs/user/guide.md")
        self.commit()
        self.assertEqual(self.check("--base", self.base)[0], 0)

    def test_the_label_skips_the_docs_rule(self):
        self.write("app/api.py")
        self.commit()
        self.assertEqual(self.check("--base", self.base, "--no-docs-needed")[0], 0)

    def test_ci_files_are_not_app_code(self):
        self.write(".github/workflows/ci.json")
        self.write("setup.cfg")
        self.commit()
        self.assertEqual(self.check("--base", self.base)[0], 0)

    def test_a_rename_of_code_counts_as_a_change(self):
        self.write("app/a.py", "a = 1\n")
        self.commit()
        base = self.git("rev-parse", "HEAD")
        self.git("mv", "app/a.py", "app/b.py")
        self.commit()
        self.assertEqual(self.check("--base", base)[0], 1)


if __name__ == "__main__":
    unittest.main()
