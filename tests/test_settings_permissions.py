"""Check the permission rules in standards/claude-settings.json against sample commands.

Claude Code matches a rule as a glob on the command text: `*` matches any text,
also spaces and slashes. A deny or ask rule fires when any subcommand matches
(https://code.claude.com/docs/en/permissions). This test uses the same glob
rule on each simple command, so a rule that stops matching its case fails here.
"""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYERS = json.loads((ROOT / "standards" / "claude-settings.json").read_text())["layers"]


def rules(layer, action, tool):
    """Glob patterns of one tool in a layer's permissions list."""
    prefix = f"{tool}("
    return [r[len(prefix) : -1] for r in LAYERS[layer]["permissions"].get(action, []) if r.startswith(prefix)]


def fires(patterns, text):
    return any(re.fullmatch(".*".join(re.escape(part) for part in p.split("*")), text) for p in patterns)


class GlobalPermissionsTest(unittest.TestCase):
    def deny(self, command):
        return fires(rules("global", "deny", "Bash"), command)

    def ask(self, command):
        return fires(rules("global", "ask", "Bash"), command)

    def test_force_push_is_denied_in_every_position(self):
        for command in (
            "git push --force origin x",
            "git push -f",
            "git push origin x --force-with-lease",
            "git push origin x -f",
            "git -C /r push origin x --force",
        ):
            self.assertTrue(self.deny(command), command)

    def test_normal_push_and_commit_are_not_denied(self):
        for command in (
            "git push origin feat/1-x",
            "git push -u origin docs/x",
            "git commit -m 'no --force here'",
        ):
            self.assertFalse(self.deny(command), command)

    def test_force_worktree_remove_is_denied(self):
        for command in (
            "git worktree remove --force /w",
            "git worktree remove /w --force",
            "git worktree remove -f -f /w",
        ):
            self.assertTrue(self.deny(command), command)
        self.assertFalse(self.deny("git worktree remove /w"))

    def test_the_agent_never_marks_a_pr_ready(self):
        for command in ("gh pr ready 84", "gh pr ready", "gh pr ready 84 --undo"):
            self.assertTrue(self.deny(command), command)
        for command in ("gh pr view 84", "gh pr list --draft", "gh pr checks 84"):
            self.assertFalse(self.deny(command), command)

    def test_risky_commands_ask(self):
        for command in (
            "git reset --hard HEAD~1",
            "git -C /r reset --hard",
            "git branch -D feat/x",
            "gh pr merge 52 --squash",
        ):
            self.assertTrue(self.ask(command), command)
        for command in ("git reset HEAD file.py", "git branch -a", "gh pr view 52"):
            self.assertFalse(self.ask(command), command)


class FrappeAppPermissionsTest(unittest.TestCase):
    def deny(self, command):
        return fires(rules("frappe-app", "deny", "Bash"), command)

    def test_commit_and_issue_commands_do_not_prompt(self):
        for command in (
            "git commit -m x",
            "git -C /r commit -m x",
            "gh issue create --title t",
            "gh issue comment 5 --body b",
        ):
            self.assertTrue(fires(rules("frappe-app", "allow", "Bash"), command), command)
            self.assertFalse(fires(rules("frappe-app", "ask", "Bash"), command), command)

    def test_push_and_pr_create_still_ask(self):
        for command in ("git push origin feat/1-x", "gh pr create --draft"):
            self.assertTrue(fires(rules("frappe-app", "ask", "Bash"), command), command)

    def test_bench_commands_the_user_runs_are_denied(self):
        for command in (
            "bench --site dev migrate",
            "bench backup",
            "bench --site s run-tests --module m",
            "bench drop-site x",
            "bench update",
            "bench setup requirements",
        ):
            self.assertTrue(self.deny(command), command)

    def test_bench_force_is_denied(self):
        self.assertTrue(self.deny("bench --site s install-app x --force"))

    def test_other_bench_commands_are_not_denied(self):
        for command in (
            "bench --site s mariadb",
            "bench --site s console",
            "bench version",
            "bench --site s execute frappe.utils.update_x",
        ):
            self.assertFalse(self.deny(command), command)

    def test_core_edit_is_denied(self):
        patterns = [p.replace("**/", "*") for p in rules("frappe-app", "deny", "Edit")]
        self.assertTrue(fires(patterns, "/home/u/v12/apps/frappe/frappe/__init__.py"))
        self.assertTrue(fires(patterns, "/home/u/v12/apps/erpnext/erpnext/x.py"))
        self.assertFalse(fires(patterns, "/home/u/v12/apps/rigpl_erpnext/hooks.py"))


if __name__ == "__main__":
    unittest.main()
