import json
import subprocess
import tempfile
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

    def test_the_script_comes_from_the_same_ai_coding_commit(self):
        checkout = next(s for s in self.steps if s.get("with", {}).get("repository"))
        self.assertEqual(checkout["with"]["ref"], "${{ job.workflow_sha }}")

    def test_runs_the_lint_and_the_link_check_even_after_a_failure(self):
        for action in ("DavidAnson/markdownlint-cli2-action@", "lycheeverse/lychee-action@"):
            step = next(s for s in self.steps if s.get("uses", "").startswith(action))
            self.assertEqual(step["if"], "${{ !cancelled() }}")

    def test_passes_the_base_and_the_label_of_a_pull_request(self):
        step = next(s for s in self.steps if "docs-check.py" in s.get("run", ""))
        # The first parent of the merge commit is the base that GitHub merged with. The
        # base SHA of the event can be older.
        self.assertEqual(
            step["env"]["PR_BASE"], "${{ github.event_name == 'pull_request' && 'HEAD^1' || '' }}"
        )
        self.assertIn("no-docs-needed", step["env"]["NO_DOCS"])

    def test_copies_the_shared_lint_config_only_when_the_repo_has_none(self):
        step = next(s for s in self.steps if "lint config" in s.get("name", ""))
        for own in (None, ".markdownlint-cli2.yaml", ".markdownlint.json"):
            with self.subTest(own=own), tempfile.TemporaryDirectory() as tmp:
                shared = Path(tmp, ".ai-coding", "standards", ".markdownlint-cli2.jsonc")
                shared.parent.mkdir(parents=True)
                shared.write_text("{}")
                if own:
                    Path(tmp, own).write_text("{}")
                subprocess.run(["bash", "-e", "-c", step["run"]], cwd=tmp, check=True, timeout=30)
                self.assertEqual(Path(tmp, ".markdownlint-cli2.jsonc").exists(), own is None)

    def test_the_default_lint_config_turns_long_lines_off_and_keeps_alt_text(self):
        config = json.loads((ROOT / "standards" / ".markdownlint-cli2.jsonc").read_text())["config"]
        self.assertFalse(config["MD013"])
        self.assertTrue(config["MD045"])


if __name__ == "__main__":
    unittest.main()
