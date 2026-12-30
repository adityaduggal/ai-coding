import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class WorktreeExitRuleTest(unittest.TestCase):
    def test_rule_is_in_both_rule_files(self):
        for name in ("gh-workflow.md", "git-branches.md"):
            text = (ROOT / "rules" / name).read_text()
            self.assertIn("ExitWorktree", text, name)
            self.assertIn("finish-commands.py", text, name)
            self.assertIn("pushed", text, name)
        self.assertIn("git worktree add", (ROOT / "rules" / "git-branches.md").read_text())

    def test_rule_leaves_the_old_worktree_after_clear(self):
        text = (ROOT / "rules" / "git-branches.md").read_text()
        self.assertIn("After `/clear`", text)
        self.assertIn("`ExitWorktree` with action `keep`", text)
        self.assertIn("`/clear`", (ROOT / "AGENTS.md").read_text())

    def test_rule_exits_only_when_it_is_needed(self):
        for name in ("AGENTS.md", "rules/git-branches.md"):
            text = (ROOT / name).read_text()
            self.assertIn("the hook says so", text, name)
            self.assertIn("Already in a worktree session", text, name)

    def test_rule_does_not_promise_that_exit_removes_the_lock(self):
        for name in ("gh-workflow.md", "git-branches.md"):
            text = (ROOT / "rules" / name).read_text()
            self.assertNotIn("`ExitWorktree` (action `remove`)", text, name)
