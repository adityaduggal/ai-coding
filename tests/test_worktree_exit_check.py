import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import transcripts

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "worktree-exit-check.py"


def git(path, *args):
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True)


class WorktreeExitCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.remote = base / "remote.git"
        self.main = base / "main"
        self.wt = base / "wt"
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True)
        subprocess.run(["git", "init", "-q", str(self.main)], check=True)
        git(self.main, "symbolic-ref", "HEAD", "refs/heads/master")
        for key, value in (("user.email", "t@t"), ("user.name", "t"), ("commit.gpgsign", "false")):
            git(self.main, "config", key, value)
        git(self.main, "remote", "add", "origin", str(self.remote))
        git(self.main, "commit", "-q", "--allow-empty", "-m", "init")
        git(self.main, "push", "-q", "origin", "master")
        git(self.main, "worktree", "add", "-q", "-b", "feat/1-x", str(self.wt))
        self.transcript = transcripts.write(base / "t.jsonl", transcripts.IN_WORKTREE)

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, cwd, **extra):
        payload = json.dumps(dict({"cwd": str(cwd), "transcript_path": str(self.transcript)}, **extra))
        return subprocess.run([sys.executable, str(SCRIPT)], input=payload, capture_output=True, text=True)

    def blocked(self, result):
        self.assertEqual(result.returncode, 0)
        return bool(result.stdout.strip()) and json.loads(result.stdout)["decision"] == "block"

    def commit(self):
        (self.wt / "f.txt").write_text("x")
        git(self.wt, "add", "f.txt")
        git(self.wt, "commit", "-q", "-m", "work")

    def test_new_worktree_is_not_blocked(self):
        self.assertFalse(self.blocked(self.run_hook(self.wt)))

    def test_unpushed_commit_is_not_blocked(self):
        self.commit()
        self.assertFalse(self.blocked(self.run_hook(self.wt)))

    def test_pushed_clean_worktree_is_blocked(self):
        self.commit()
        git(self.wt, "push", "-q", "-u", "origin", "feat/1-x")
        result = self.run_hook(self.wt)
        self.assertTrue(self.blocked(result))
        reason = json.loads(result.stdout)["reason"]
        self.assertIn("ExitWorktree", reason)
        self.assertIn("keep", reason)

    def test_session_outside_the_worktree_is_not_blocked(self):
        self.commit()
        git(self.wt, "push", "-q", "-u", "origin", "feat/1-x")
        transcripts.write(self.transcript, transcripts.IN_WORKTREE, transcripts.LEFT)
        self.assertFalse(self.blocked(self.run_hook(self.wt)))

    def test_unreadable_transcript_is_not_blocked(self):
        self.commit()
        git(self.wt, "push", "-q", "-u", "origin", "feat/1-x")
        self.assertFalse(self.blocked(self.run_hook(self.wt, transcript_path=self.tmp.name)))

    def test_dirty_pushed_worktree_is_not_blocked(self):
        self.commit()
        git(self.wt, "push", "-q", "-u", "origin", "feat/1-x")
        (self.wt / "g.txt").write_text("y")
        self.assertFalse(self.blocked(self.run_hook(self.wt)))

    def test_second_stop_is_not_blocked(self):
        self.commit()
        git(self.wt, "push", "-q", "-u", "origin", "feat/1-x")
        self.assertFalse(self.blocked(self.run_hook(self.wt, stop_hook_active=True)))

    def test_main_checkout_is_not_blocked(self):
        self.assertFalse(self.blocked(self.run_hook(self.main)))

    def test_not_a_repo_is_not_blocked(self):
        self.assertFalse(self.blocked(self.run_hook(self.tmp.name)))


if __name__ == "__main__":
    unittest.main()
