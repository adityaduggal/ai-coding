import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"


class HaMcpGuardTest(unittest.TestCase):
    """The agent is read-only on Home Assistant, and a critical domain is denied in every phase."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, tool, tool_input=None):
        """Return (decision, reason) of the PreToolUse hook for one MCP call."""
        event = {"tool_name": tool, "tool_input": tool_input or {}, "cwd": self.tmp.name}
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout.strip():
            return "allow", ""
        out = json.loads(result.stdout)["hookSpecificOutput"]
        return out["permissionDecision"], out["permissionDecisionReason"]

    def test_state_read_is_allowed(self):
        for tool in ("ha_get_state", "ha_search", "ha_config_get_automation", "ha_get_history"):
            self.assertEqual(
                self.hook(f"mcp__ha-mcp__{tool}", {"entity_id": "sensor.temp"})[0], "allow", tool
            )

    def test_write_and_service_tools_are_denied(self):
        for tool in ("ha_call_service", "ha_config_set_automation", "ha_restart", "ha_manage_backup"):
            decision, reason = self.hook(f"mcp__ha-mcp__{tool}", {"domain": "light", "service": "turn_on"})
            self.assertEqual(decision, "deny", tool)
            self.assertIn("ha-mcp-read-only", reason)

    def test_any_server_name_is_covered(self):
        self.assertEqual(self.hook("mcp__my-home__ha_call_service", {"domain": "light"})[0], "deny")

    def test_a_tool_of_another_server_is_not_touched(self):
        self.assertEqual(self.hook("mcp__other__call_service", {"domain": "lock"})[0], "allow")

    def test_critical_domain_is_named_in_the_denial(self):
        for tool_input in (
            {"domain": "lock", "service": "unlock"},
            {"domain": "light", "service": "turn_on", "data": {"entity_id": "lock.front_door"}},
            {"entity_ids": ["light.a", "alarm_control_panel.home"]},
        ):
            decision, reason = self.hook("mcp__ha-mcp__ha_bulk_control", tool_input)
            self.assertEqual(decision, "deny", tool_input)
            self.assertIn("ha-mcp-critical-domain", reason, tool_input)

    def test_a_plain_domain_is_not_critical(self):
        _, reason = self.hook("mcp__ha-mcp__ha_call_service", {"domain": "light", "service": "turn_on"})
        self.assertNotIn("ha-mcp-critical-domain", reason)
        _, reason = self.hook("mcp__ha-mcp__ha_call_service", {"entity_id": "sensor.door_lock_battery"})
        self.assertNotIn("ha-mcp-critical-domain", reason)


if __name__ == "__main__":
    unittest.main()
