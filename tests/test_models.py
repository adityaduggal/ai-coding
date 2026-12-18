import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import workflows  # noqa: E402


class ModelsTest(unittest.TestCase):
    def test_claude_tiers(self):
        self.assertEqual(workflows.model_for_tier("large", "claude"), "claude-opus-5-5")
        self.assertEqual(workflows.model_for_tier("mid", "claude"), "claude-sonnet-5-5")
        self.assertEqual(workflows.model_for_tier("small", "claude"), "claude-haiku-5-5")

    def test_every_agent_step_resolves_for_every_provider(self):
        data = workflows.load_workflows()
        providers = workflows.providers()
        self.assertIn("claude", providers)
        for name, workflow in data["workflows"].items():
            for step in workflow["steps"]:
                if step.get("user_only") and "tier" not in step:
                    continue
                for provider in providers:
                    self.assertTrue(
                        workflows.resolve(name, step["id"], provider), (name, step["id"], provider)
                    )

    def test_every_provider_has_three_tiers_and_how_to_read(self):
        for name, provider in workflows.load_models().items():
            self.assertEqual(set(provider["tiers"]), {"large", "mid", "small"}, name)
            self.assertTrue(provider.get("how_to_read"), name)

    def test_step_without_a_tier_has_no_model(self):
        self.assertIsNone(workflows.resolve("feature", "push", "claude"))

    def test_check_env_uses_the_small_tier(self):
        self.assertEqual(workflows.resolve("bugfix", "check-env", "claude"), "claude-haiku-5-5")

    def test_unknown_provider_raises(self):
        with self.assertRaises(KeyError):
            workflows.resolve("feature", "plan", "nope")

    def test_unknown_workflow_or_step_raises(self):
        with self.assertRaises(KeyError):
            workflows.resolve("nope", "plan", "claude")
        with self.assertRaises(KeyError):
            workflows.resolve("feature", "nope", "claude")

    def test_each_provider_names_all_three_tiers(self):
        data = yaml.safe_load((ROOT / "standards" / "models.yml").read_text())
        for provider, entry in data["providers"].items():
            self.assertEqual(set(entry["tiers"]), {"large", "mid", "small"}, provider)

    def test_each_provider_says_how_the_agent_tool_reads_the_tier(self):
        data = yaml.safe_load((ROOT / "standards" / "models.yml").read_text())
        for provider, entry in data["providers"].items():
            self.assertTrue(entry["how_to_read"], provider)


if __name__ == "__main__":
    unittest.main()
