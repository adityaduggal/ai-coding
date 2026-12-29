import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"


class WebModelGuardTest(unittest.TestCase):
    """Web search and page reading run on Haiku only (#109)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, tool, **fields):
        event = {"tool_name": tool, "tool_input": {"query": "x"}, "cwd": self.tmp.name, **fields}
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True, text=True
        )
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        if not result.stdout.strip():
            return "allow", ""
        out = json.loads(result.stdout)["hookSpecificOutput"]
        return out["permissionDecision"], out["permissionDecisionReason"]

    def test_other_models_are_denied_and_sent_to_web_lookup(self):
        for tool in ("WebSearch", "WebFetch"):
            for model in ("claude-opus-5-6", "claude-sonnet-5-6"):
                decision, reason = self.hook(tool, model=model)
                self.assertEqual(decision, "deny", (tool, model))
                self.assertIn("web-lookup", reason)

    def test_a_subagent_on_another_model_is_denied(self):
        decision, _ = self.hook("WebSearch", model="claude-opus-5-6", agent_id="a1", agent_type="ai-large")
        self.assertEqual(decision, "deny")

    def test_haiku_is_allowed(self):
        for tool in ("WebSearch", "WebFetch"):
            decision, _ = self.hook(tool, model="claude-haiku-5-5", agent_id="a1", agent_type="web-lookup")
            self.assertEqual(decision, "allow", tool)

    def test_a_call_without_a_model_is_allowed(self):
        self.assertEqual(self.hook("WebSearch")[0], "allow")

    def test_the_hook_matcher_covers_the_web_tools(self):
        settings = json.loads((ROOT / "standards" / "claude-settings.json").read_text())
        groups = settings["layers"]["global"]["hooks"]["PreToolUse"]
        matcher = next(g["matcher"] for g in groups if "guard.py" in g["hooks"][0]["command"])
        for tool in ("WebSearch", "WebFetch"):
            self.assertTrue(re.fullmatch(matcher, tool), tool)


if __name__ == "__main__":
    unittest.main()
