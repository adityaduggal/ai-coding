import sys
import tempfile
import unittest
from pathlib import Path

import transcripts

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "lib"))
import worktreestate  # noqa: E402


class InWorktreeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def state(self, *rows):
        return worktreestate.in_worktree(transcripts.write(self.path, *rows))

    def test_last_row_with_a_session_is_in_a_worktree(self):
        self.assertTrue(self.state(transcripts.LEFT, transcripts.IN_WORKTREE, transcripts.ASSISTANT))

    def test_last_row_without_a_session_is_not(self):
        self.assertFalse(self.state(transcripts.IN_WORKTREE, transcripts.LEFT))

    def test_no_row_is_not(self):
        self.assertFalse(self.state(transcripts.CLEAR))

    def test_bad_lines_are_skipped(self):
        bad = 'not json "worktree-state"'
        self.assertTrue(self.state(transcripts.IN_WORKTREE, bad, '["worktree-state"]'))

    def test_missing_file_is_not(self):
        self.assertFalse(worktreestate.in_worktree(self.path))
        self.assertFalse(worktreestate.in_worktree(None))


if __name__ == "__main__":
    unittest.main()
