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
SETTINGS = json.loads((ROOT / "standards" / "claude-settings.json").read_text())
LAYERS = SETTINGS["layers"]
RETIRED = SETTINGS["retired"]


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


class PowerShellTwinTest(unittest.TestCase):
    """A Bash rule does not match the PowerShell tool, the main shell on Windows (#191)."""

    def test_every_global_bash_rule_has_a_powershell_twin(self):
        for action in ("deny", "ask"):
            self.assertEqual(rules("global", action, "PowerShell"), rules("global", action, "Bash"), action)

    def test_the_twins_fire_on_the_same_commands(self):
        for command in ("git push --force origin x", "git worktree remove --force /w", "gh pr ready 84"):
            self.assertTrue(fires(rules("global", "deny", "PowerShell"), command), command)
        for command in ("git reset --hard HEAD~1", "git branch -D feat/x", "gh pr merge 52 --squash"):
            self.assertTrue(fires(rules("global", "ask", "PowerShell"), command), command)
        self.assertFalse(fires(rules("global", "deny", "PowerShell"), "git push origin feat/1-x"))


class ToolingLayerTest(unittest.TestCase):
    def test_the_layer_runs_the_env_prompt_hook(self):
        entries = LAYERS["tooling"]["hooks"]["UserPromptSubmit"]
        self.assertTrue(any("env-prompt.py" in h["command"] for e in entries for h in e["hooks"]))


class HaMcpPermissionsTest(unittest.TestCase):
    """Names are from the ha-mcp README (server registered as ha-mcp), not yet checked against the server.

    The lists are in the home-assistant layer. The guard sorts the service calls into tiers (#179)."""

    def listed(self, action, layer="home-assistant"):
        return set(LAYERS[layer]["permissions"].get(action, []))

    def test_state_reads_are_allowed(self):
        for tool in ("ha_get_state", "ha_search", "ha_get_history", "ha_config_get_automation"):
            self.assertIn(f"mcp__ha-mcp__{tool}", self.listed("allow"), tool)

    def test_service_tools_are_allowed_because_the_guard_decides(self):
        for tool in ("ha_call_service", "ha_call_event", "ha_bulk_control"):
            self.assertIn(f"mcp__ha-mcp__{tool}", self.listed("allow"), tool)

    def test_config_and_admin_tools_ask(self):
        for tool in (
            "ha_restart",
            "ha_config_set_automation",
            "ha_manage_backup",
            "ha_write_file",
            "ha_set_integration",
        ):
            self.assertIn(f"mcp__ha-mcp__{tool}", self.listed("ask"), tool)

    def test_nothing_is_denied_in_the_layer(self):
        self.assertEqual(self.listed("deny"), set())

    def test_no_tool_is_both_allowed_and_asked(self):
        self.assertEqual(self.listed("allow") & self.listed("ask"), set())

    def test_files_and_cameras_ask(self):
        for tool in ("ha_read_file", "ha_get_camera_image", "ha_config_get_yaml"):
            self.assertIn(f"mcp__ha-mcp__{tool}", self.listed("ask"), tool)

    def test_the_global_layer_holds_no_ha_tool(self):
        for action in ("allow", "deny", "ask"):
            self.assertEqual({t for t in self.listed(action, "global") if "__ha_" in t}, set(), action)

    def test_sync_removes_the_old_global_entries(self):
        retired = RETIRED["global"]["permissions"]
        self.assertIn("mcp__ha-mcp__ha_call_service", retired["deny"])
        self.assertIn("mcp__ha-mcp__ha_get_state", retired["allow"])
        self.assertIn("mcp__ha-mcp__ha_read_file", retired["ask"])

    def test_the_layer_runs_the_env_prompt_hook(self):
        commands = [
            h["command"] for e in LAYERS["home-assistant"]["hooks"]["UserPromptSubmit"] for h in e["hooks"]
        ]
        self.assertTrue(any("env-prompt.py" in c for c in commands))

    def test_the_guard_hook_sees_the_ha_tools(self):
        matcher = next(
            h["matcher"]
            for h in LAYERS["global"]["hooks"]["PreToolUse"]
            if "guard.py" in h["hooks"][0]["command"]
        )
        self.assertTrue(re.fullmatch(matcher, "mcp__ha-mcp__ha_call_service"))
        self.assertTrue(re.fullmatch(matcher, "Bash"))
        self.assertFalse(re.fullmatch(matcher, "mcp__other__search"))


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
