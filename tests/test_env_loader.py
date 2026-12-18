import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import env  # noqa: E402

ENV_SH = ROOT / "scripts" / "lib" / "env.sh"


class EnvLoaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self._saved = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved)
        self.tmp.cleanup()

    def write(self, text):
        (self.repo / ".env").write_text(text)

    def test_load_parses_quotes_blanks_and_comments(self):
        self.write("# note\n\nSITE='a.local'\nBASE_BRANCH=\"version-13\"\nexport X_Y=1\n")
        values = env.load(self.repo)
        self.assertEqual(values["SITE"], "a.local")
        self.assertEqual(values["BASE_BRANCH"], "version-13")
        self.assertEqual(values["X_Y"], "1")

    def test_process_env_wins(self):
        self.write("SITE=file\n")
        os.environ["SITE"] = "shell"
        self.assertEqual(env.load(self.repo)["SITE"], "shell")

    def test_require_returns_only_named_values(self):
        self.write("SITE=a\nFRAPPE_MAJOR=13\n")
        os.environ.pop("SITE", None)
        self.assertEqual(env.require(self.repo, ["SITE"]), {"SITE": "a"})

    def test_require_names_every_missing_or_empty_variable_in_one_line(self):
        self.write("SITE=\nFRAPPE_MAJOR=13\n")
        for name in ("SITE", "BASE_BRANCH", "FRAPPE_MAJOR"):
            os.environ.pop(name, None)
        with self.assertRaises(env.EnvError) as caught:
            env.require(self.repo, ["SITE", "FRAPPE_MAJOR", "BASE_BRANCH"])
        message = str(caught.exception)
        self.assertNotIn("\n", message)
        self.assertIn("SITE", message)
        self.assertIn("BASE_BRANCH", message)
        self.assertNotIn("FRAPPE_MAJOR", message)

    def test_require_without_env_file_names_the_template(self):
        os.environ.pop("SITE", None)
        with self.assertRaises(env.EnvError) as caught:
            env.require(self.repo, ["SITE"])
        self.assertIn(".env.example", str(caught.exception))

    def test_linked_worktree_uses_the_main_checkout_env(self):
        main = self.repo / "main"
        main.mkdir()
        for args in (
            ["init", "-q"],
            ["config", "user.email", "t@example.com"],
            ["config", "user.name", "t"],
            ["commit", "-q", "--allow-empty", "-m", "i"],
        ):
            subprocess.run(["git", *args], cwd=main, check=True, capture_output=True)
        linked = self.repo / "linked"
        subprocess.run(
            ["git", "worktree", "add", "-q", str(linked)], cwd=main, check=True, capture_output=True
        )
        (main / ".env").write_text("SITE=from-main\n")
        os.environ.pop("SITE", None)
        self.assertEqual(env.env_file(linked), main / ".env")
        self.assertEqual(env.load(linked)["SITE"], "from-main")

    def test_own_env_beats_the_main_checkout(self):
        (self.repo / ".env").write_text("SITE=own\n")
        self.assertEqual(env.env_file(self.repo), self.repo / ".env")

    def test_no_env_anywhere_gives_none(self):
        self.assertIsNone(env.env_file(self.repo))

    def shell(self, names):
        clean = {k: v for k, v in os.environ.items() if k not in ("SITE", "BASE_BRANCH")}
        return subprocess.run(
            ["bash", "-c", f'. "{ENV_SH}" "{self.repo}" {names} && echo "$SITE"'],
            capture_output=True,
            text=True,
            env=clean,
        )

    def test_shell_loader_exports_values(self):
        self.write("SITE=a.local\n")
        self.assertEqual(self.shell("SITE").stdout.strip(), "a.local")

    def test_shell_loader_fails_with_one_line_on_missing_value(self):
        self.write("SITE=\n")
        out = self.shell("SITE BASE_BRANCH")
        self.assertNotEqual(out.returncode, 0)
        self.assertEqual(len(out.stderr.strip().splitlines()), 1)
        self.assertIn("SITE", out.stderr)
        self.assertIn("BASE_BRANCH", out.stderr)


if __name__ == "__main__":
    unittest.main()
