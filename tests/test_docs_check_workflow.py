import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "docs-check-reusable.yml"


class DocsCheckWorkflowTest(unittest.TestCase):
    """The reusable docs check that each app calls (docs/specs/doc-generator.md)."""

    def setUp(self):
        data = yaml.safe_load(WORKFLOW.read_text())
        # YAML 1.1 reads the key `on` as True.
        self.on = data.pop("on", data.pop(True, None))
        self.steps = data["jobs"]["run"]["steps"]

    def test_is_callable_from_other_repos(self):
        self.assertIn("workflow_call", self.on)

    def test_runs_the_lint_and_the_link_check_even_after_a_failure(self):
        for action in ("DavidAnson/markdownlint-cli2-action@", "lycheeverse/lychee-action@"):
            step = next(s for s in self.steps if s.get("uses", "").startswith(action))
            self.assertEqual(step["if"], "${{ !cancelled() }}")

    def test_passes_the_base_and_the_label_of_a_pull_request(self):
        step = next(s for s in self.steps if "docs-check.py" in s.get("run", ""))
        self.assertIn("pull_request.base.sha", step["env"]["PR_BASE"])
        self.assertIn("no-docs-needed", step["env"]["NO_DOCS"])

    def test_the_default_lint_config_turns_long_lines_off_and_keeps_alt_text(self):
        config = json.loads((ROOT / "standards" / ".markdownlint-cli2.jsonc").read_text())["config"]
        self.assertFalse(config["MD013"])
        self.assertTrue(config["MD045"])


if __name__ == "__main__":
    unittest.main()
