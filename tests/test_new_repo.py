import contextlib
import importlib.util
import io
import os
import shutil
import tempfile
import unittest
import unittest.mock
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("new_repo", ROOT / "scripts" / "new-repo.py")
new_repo = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(new_repo)
REAL_RUN = new_repo.run
FAKED_SCRIPTS = ("gh-labels-sync.sh", "gh-ruleset.py", "setup-repo.py")


class FakeGitHub:
    """Stands in for gh, git push and the scripts that call GitHub. Other commands run for real."""

    def __init__(self):
        self.repo = self.pushed = self.delete_on_merge = False
        self.changes = []

    def __call__(self, args, cwd=None):
        args = [str(a) for a in args]
        if args[0] == "gh":
            return self.gh(args[1:])
        if args[0] == "git" and "push" in args:
            self.pushed = True
            self.changes.append("push")
            return 0, ""
        name = Path(args[1]).name if len(args) > 1 else ""
        if name in FAKED_SCRIPTS:
            self.changes.append(name)
            if name == "setup-repo.py":
                return 1, "check-env: branch main is protected: make a gh issue\nsetup-repo: done"
            return 0, ""
        return REAL_RUN(args, cwd)

    def gh(self, args):
        if args[:2] == ["repo", "view"]:
            return (0, "") if self.repo else (1, "not found")
        if args[:2] == ["repo", "create"]:
            self.repo = True
            self.changes.append("repo create")
            return 0, ""
        if "PATCH" in args:
            self.delete_on_merge = True
            self.changes.append("delete_branch_on_merge")
            return 0, ""
        if "/branches/" in args[1]:
            return (0, "main") if self.pushed else (1, "not found")
        return (0, "true") if self.delete_on_merge else (0, "false")


class NewRepoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "ha"
        config = self.tmp / "repos.json"
        shutil.copy(ROOT / "standards" / "repos.json", config)
        self.config = config
        env = {
            "SYNC_REPOS_CONFIG": str(config),
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        patcher = unittest.mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.github = FakeGitHub()
        patcher = unittest.mock.patch.object(new_repo, "run", self.github)
        patcher.start()
        self.addCleanup(patcher.stop)

    def new_repo(self, *flags):
        argv = ["ha", "--type", "home-assistant", "--path", str(self.repo), "--owner", "me", *flags]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = new_repo.main(argv)
        return code, out.getvalue()

    def snapshot(self):
        files = {}
        for path in sorted(self.tmp.rglob("*")):
            if path.is_file() and ".git" not in path.relative_to(self.tmp).parts:
                files[path.relative_to(self.tmp).as_posix()] = path.read_bytes()
        head = REAL_RUN(["git", "-C", str(self.repo), "rev-parse", "HEAD"]) if self.repo.exists() else None
        return files, head

    def test_dry_run_changes_nothing(self):
        before = self.snapshot()
        code, out = self.new_repo()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.repo.exists())
        self.assertEqual(self.github.changes, [])
        self.assertIn("would create the private GitHub repo me/ha", out)
        self.assertIn("dry run, nothing changed", out)

    def test_apply_sets_up_the_repo(self):
        code, out = self.new_repo("--apply")
        self.assertEqual(code, 0, out)
        for name in (
            "AGENTS.md",
            "CLAUDE.md",
            ".mcp.json",
            "docs/specs/README.md",
            "ai-coding.json",
            ".gitignore",
        ):
            self.assertTrue((self.repo / name).is_file(), name)
        self.assertIn("GH_REPO=me/ha", (self.repo / ".env.example").read_text())
        tracked = REAL_RUN(["git", "-C", str(self.repo), "ls-files"])[1].splitlines()
        self.assertIn("ai-coding.json", tracked)
        self.assertEqual(REAL_RUN(["git", "-C", str(self.repo), "branch", "--show-current"])[1], "main")
        self.assertIn('"name": "ha"', self.config.read_text())
        self.assertIn("repo create", self.github.changes)
        self.assertIn("check-env.py is clean", out)
        self.assertIn("gh issue create --repo me/ha", out)

    def test_second_run_changes_nothing(self):
        self.new_repo("--apply")
        before = self.snapshot()
        self.github.changes = []
        code, out = self.new_repo("--apply")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([c for c in self.github.changes if c not in FAKED_SCRIPTS], [])

    def test_folder_with_files_needs_adopt(self):
        self.repo.mkdir()
        (self.repo / "configuration.yaml").write_text("homeassistant:\n")
        with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
            self.new_repo()
        self.assertEqual(raised.exception.code, 2)

    def test_adopt_keeps_the_existing_files_and_commits_none_of_them(self):
        self.repo.mkdir()
        (self.repo / "configuration.yaml").write_text("homeassistant:\n")
        (self.repo / "AGENTS.md").write_text("# mine\n")
        (self.repo / "CLAUDE.md").write_text("mine\n")
        code, out = self.new_repo("--adopt", "--apply")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.repo / "AGENTS.md").read_text(), "# mine\n")
        self.assertEqual((self.repo / "CLAUDE.md").read_text(), "mine\n")
        self.assertEqual((self.repo / "configuration.yaml").read_text(), "homeassistant:\n")
        tracked = REAL_RUN(["git", "-C", str(self.repo), "ls-files"])[1].splitlines()
        self.assertNotIn("configuration.yaml", tracked)
        self.assertFalse((self.repo / "GEMINI.md").exists())

    def test_repos_json_keeps_its_format(self):
        self.new_repo("--apply")
        original = (ROOT / "standards" / "repos.json").read_text()
        entry = (
            '{"name": "ha", "path": "%s", "base": "main", "dependent": true}' % self.repo.resolve().as_posix()
        )
        head, tail = original.rsplit("\n\t]", 1)
        self.assertEqual(self.config.read_text(), "%s,\n\t\t%s\n\t]%s" % (head, entry, tail))


class ScriptPathTest(unittest.TestCase):
    def test_bash_gets_a_path_with_forward_slashes(self):
        root = PureWindowsPath("D:/coding/ai-coding")
        with unittest.mock.patch.object(new_repo, "ROOT", root):
            with unittest.mock.patch.object(new_repo, "run") as run:
                new_repo.script("gh-labels-sync.sh", "o/r")
        run.assert_called_once_with(["bash", "D:/coding/ai-coding/scripts/gh-labels-sync.sh", "o/r"])


if __name__ == "__main__":
    unittest.main()
