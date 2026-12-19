import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"


class GuardCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, tool, tool_input=None):
        """Return (decision, reason) of the PreToolUse hook for one MCP call."""
        event = {"tool_name": tool, "tool_input": tool_input or {}, "cwd": self.cwd}
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout.strip():
            return "allow", ""
        out = json.loads(result.stdout)["hookSpecificOutput"]
        return out["permissionDecision"], out["permissionDecisionReason"]

    def call(self, domain, service, **data):
        return self.hook("mcp__ha-mcp__ha_call_service", {"domain": domain, "service": service, **data})


class OutsideHomeAssistantRepoTest(GuardCase):
    """Outside a home-assistant repo the agent is read-only on Home Assistant."""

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


class HomeAssistantRepoCase(GuardCase):
    def setUp(self):
        super().setUp()
        subprocess.run(["git", "init", "-q", self.cwd], check=True, capture_output=True)
        (Path(self.cwd) / "ai-coding.json").write_text('{"type": "home-assistant"}')


class HomeAssistantRepoTierTest(HomeAssistantRepoCase):
    """In a home-assistant repo the guard sorts each call into a tier (#179)."""

    def test_the_blanket_deny_does_not_apply(self):
        decision, reason = self.call("light", "turn_on", entity_id="light.living_room")
        self.assertNotIn("ha-mcp-read-only", reason)
        self.assertEqual(decision, "allow")

    def test_one_entity_of_a_plain_domain_runs(self):
        for domain, service, entity in (
            ("light", "turn_on", "light.living_room"),
            ("media_player", "media_pause", "media_player.tv"),
            ("switch", "turn_off", "switch.fan"),
        ):
            self.assertEqual(self.call(domain, service, entity_id=entity)[0], "allow", domain)

    def test_a_group_an_area_or_all_asks(self):
        for data in (
            {"area_id": "kitchen"},
            {"floor_id": "ground"},
            {"label_id": "night"},
            {"entity_id": "all"},
            {"entity_id": ["light.a", "light.b"]},
        ):
            decision, reason = self.call("light", "turn_on", **data)
            self.assertEqual(decision, "ask", data)
            self.assertIn("ha-mcp-group-control", reason, data)

    def test_a_critical_domain_asks_and_names_the_entity_and_the_effect(self):
        decision, reason = self.call("lock", "unlock", entity_id="lock.front_door")
        self.assertEqual(decision, "ask")
        self.assertIn("ha-mcp-critical-domain", reason)
        self.assertIn("lock.unlock", reason)
        self.assertIn("lock.front_door", reason)

    def test_a_critical_entity_in_a_plain_call_asks(self):
        decision, reason = self.hook(
            "mcp__ha-mcp__ha_bulk_control", {"entity_ids": ["light.a", "alarm_control_panel.home"]}
        )
        self.assertEqual(decision, "ask")
        self.assertIn("alarm_control_panel.home", reason)

    def test_a_restart_through_a_service_call_asks(self):
        decision, reason = self.call("homeassistant", "restart")
        self.assertEqual(decision, "ask")
        self.assertIn("homeassistant.restart", reason)

    def test_t2_config_tools_ask(self):
        for tool in (
            "ha_config_set_automation",
            "ha_config_remove_script",
            "ha_write_file",
            "ha_reload_core",
        ):
            decision, reason = self.hook(f"mcp__ha-mcp__{tool}", {"config": {}})
            self.assertEqual(decision, "ask", tool)
            self.assertIn("ha-mcp-t2-config", reason, tool)

    def test_t3_admin_tools_ask(self):
        for tool in (
            "ha_restart",
            "ha_manage_backup",
            "ha_manage_addon",
            "ha_set_integration",
            "ha_remove_device",
        ):
            decision, reason = self.hook(f"mcp__ha-mcp__{tool}", {})
            self.assertEqual(decision, "ask", tool)
            self.assertIn("ha-mcp-t3-admin", reason, tool)

    def test_reads_run(self):
        for tool in ("ha_get_state", "ha_search", "ha_get_history", "ha_config_get_automation"):
            self.assertEqual(
                self.hook(f"mcp__ha-mcp__{tool}", {"entity_id": "sensor.temp"})[0], "allow", tool
            )

    def test_a_sensor_named_like_a_lock_is_not_critical(self):
        _, reason = self.hook("mcp__ha-mcp__ha_call_service", {"entity_id": "sensor.door_lock_battery"})
        self.assertNotIn("ha-mcp-critical-domain", reason)

    def test_a_tool_of_another_server_is_not_touched(self):
        self.assertEqual(self.hook("mcp__other__call_service", {"domain": "lock"})[0], "allow")


class CriticalDomainPolicyTest(HomeAssistantRepoCase):
    """A repo adds critical domains in policy/critical-domains.yaml and never removes one."""

    def write_policy(self, text):
        path = Path(self.cwd) / "policy"
        path.mkdir(exist_ok=True)
        (path / "critical-domains.yaml").write_text(text)

    def test_a_repo_domain_asks(self):
        self.write_policy("domains:\n  - garage_door  # the big one\n")
        decision, reason = self.call("garage_door", "open", entity_id="garage_door.main")
        self.assertEqual(decision, "ask")
        self.assertIn("ha-mcp-critical-domain", reason)

    def test_without_the_domain_the_same_call_runs(self):
        self.assertEqual(self.call("garage_door", "open", entity_id="garage_door.main")[0], "allow")

    def test_a_repo_cannot_remove_a_critical_domain(self):
        self.write_policy("domains:\n  - garage_door\n")
        self.assertEqual(self.call("lock", "unlock", entity_id="lock.front_door")[0], "ask")

    def test_an_empty_policy_file_changes_nothing(self):
        self.write_policy("")
        self.assertEqual(self.call("lock", "unlock", entity_id="lock.front_door")[0], "ask")
        self.assertEqual(self.call("light", "turn_on", entity_id="light.a")[0], "allow")


if __name__ == "__main__":
    unittest.main()
