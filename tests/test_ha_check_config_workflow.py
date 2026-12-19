import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REUSABLE = ROOT / ".github" / "workflows" / "ha-check-config-reusable.yml"
CALLER = ROOT / "standards" / "workflows" / "ha-check-config-caller.yml"


def load(path):
    data = yaml.safe_load(path.read_text())
    data["on"] = data.pop("on", data.pop(True, None))  # YAML 1.1 reads `on` as True
    return data


class ReusableWorkflowTest(unittest.TestCase):
    """A bad automation in a pull request fails CI (issue #178)."""

    def setUp(self):
        self.workflow = load(REUSABLE)
        self.job = self.workflow["jobs"]["run"]
        self.runs = "\n".join(step.get("run", "") for step in self.job["steps"])

    def test_is_callable_from_other_repos(self):
        self.assertIn("workflow_call", self.workflow["on"])

    def test_runs_check_config_in_the_ha_container(self):
        self.assertIn("ghcr.io/home-assistant/home-assistant:$HA_VERSION", self.runs)
        self.assertIn("--entrypoint hass", self.runs)
        self.assertIn("--script check_config", self.runs)

    def test_the_container_fails_the_job(self):
        # No `|| true`, no continue-on-error: a non-zero exit of check_config fails the check.
        self.assertNotIn("|| true", self.runs)
        for step in self.job["steps"]:
            self.assertNotIn("continue-on-error", step)

    def test_stub_secrets_run_before_check_config(self):
        self.assertLess(self.runs.index("ha-stub-secrets.py"), self.runs.index("check_config"))

    def test_the_stub_script_comes_from_the_same_ai_coding_commit(self):
        checkout = [s for s in self.job["steps"] if s.get("with", {}).get("repository")][0]
        self.assertEqual(checkout["with"]["repository"], "adityaduggal/ai-coding")
        self.assertEqual(checkout["with"]["ref"], "${{ github.job_workflow_sha }}")
        self.assertTrue(checkout["with"]["path"].startswith("."))  # the stub script skips dot folders

    def test_a_repo_without_configuration_yaml_passes_with_a_notice(self):
        self.assertIn("::notice::", self.runs)
        guarded = [s for s in self.job["steps"] if "if" in s]
        self.assertEqual(len(guarded), 3)

    def test_inputs_reach_the_shell_through_env(self):
        # `${{ inputs.x }}` inside run: is a script injection path.
        self.assertNotIn("${{", self.runs)

    def test_no_real_secret_is_used(self):
        self.assertNotIn("${{ secrets.", REUSABLE.read_text())


class CallerTest(unittest.TestCase):
    def setUp(self):
        self.workflow = load(CALLER)

    def test_job_id_names_the_required_check(self):
        self.assertEqual(list(self.workflow["jobs"]), ["check-config"])

    def test_is_pinned_to_a_commit_marker(self):
        uses = self.workflow["jobs"]["check-config"]["uses"]
        self.assertEqual(uses, "adityaduggal/ai-coding/.github/workflows/ha-check-config-reusable.yml@PIN@")

    def test_runs_on_push_and_pull_request(self):
        self.assertEqual(set(self.workflow["on"]), {"push", "pull_request"})


if __name__ == "__main__":
    unittest.main()
