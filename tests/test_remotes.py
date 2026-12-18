import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import remotes  # noqa: E402


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class RemoteOfTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q")

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, *names):
        for name in names:
            git(self.repo, "remote", "add", name, "git@github.com:o/r.git")

    def test_only_remote_upstream(self):
        self.add("upstream")
        self.assertEqual(remotes.remote_of(self.repo, "feat/1-x", "version-13"), "upstream")

    def test_branch_remote_wins_over_base_remote(self):
        self.add("origin", "upstream", "fork")
        git(self.repo, "config", "branch.feat/1-x.remote", "fork")
        git(self.repo, "config", "branch.version-13.remote", "origin")
        self.assertEqual(remotes.remote_of(self.repo, "feat/1-x", "version-13"), "fork")
        self.assertEqual(remotes.remote_of(self.repo, "feat/2-y", "version-13"), "origin")

    def test_local_tracking_dot_is_ignored(self):
        self.add("origin")
        git(self.repo, "config", "branch.feat/1-x.remote", ".")
        self.assertEqual(remotes.remote_of(self.repo, "feat/1-x"), "origin")


if __name__ == "__main__":
    unittest.main()
