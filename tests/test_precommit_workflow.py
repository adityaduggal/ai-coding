import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


def load(name):
    data = yaml.safe_load((WORKFLOWS / name).read_text())
    # YAML 1.1 reads the key `on` as True.
    data["on"] = data.pop("on", data.pop(True, None))
    return data


def run_text(job):
    return "\n".join(step.get("run", "") for step in job["steps"])


class ReusableWorkflowTest(unittest.TestCase):
    """The reusable pre-commit workflow that every controlled repo calls."""

    def setUp(self):
        self.workflow = load("pre-commit-reusable.yml")
        self.job = self.workflow["jobs"]["run"]

    def test_is_callable_from_other_repos(self):
        self.assertIn("workflow_call", self.workflow["on"])

    def test_checks_out_the_full_history(self):
        checkout = self.job["steps"][0]
        self.assertTrue(checkout["uses"].startswith("actions/checkout@"))
        self.assertEqual(checkout["with"]["fetch-depth"], 0)

    def test_runs_pre_commit_on_the_changed_range_only(self):
        text = run_text(self.job)
        self.assertIn("pre-commit run", text)
        self.assertIn("--from-ref", text)
        self.assertIn("--to-ref", text)
        self.assertNotIn("--all-files", text)

    def test_covers_pull_request_and_push(self):
        text = run_text(self.job)
        self.assertIn("pull_request", text)
        self.assertIn("merge-base", text)

    def test_the_branch_hook_is_skipped_in_ci_only(self):
        # no-commit-to-branch fails on a push to the base branch itself.
        steps = [s for s in self.job["steps"] if "pre-commit run" in s.get("run", "")]
        self.assertEqual(steps[0]["env"]["SKIP"], "no-commit-to-branch")

    def test_a_missing_config_fails_the_check(self):
        self.assertIn(".pre-commit-config.yaml", run_text(self.job))
        self.assertIn("exit 1", run_text(self.job))


class CallerWorkflowTest(unittest.TestCase):
    """ai-coding calls the reusable workflow like the apps do."""

    def setUp(self):
        self.workflow = load("pre-commit.yml")

    def test_runs_on_push_and_pull_request(self):
        self.assertIn("push", self.workflow["on"])
        self.assertIn("pull_request", self.workflow["on"])

    def test_job_id_keeps_the_required_check_name_stable(self):
        # The required check is "pre-commit / run": caller job id, then called job id.
        job = self.workflow["jobs"]["pre-commit"]
        self.assertEqual(job["uses"], "./.github/workflows/pre-commit-reusable.yml")


if __name__ == "__main__":
    unittest.main()
