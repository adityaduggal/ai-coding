import json
import subprocess
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
STANDARDS = ROOT / "standards"
RENDER = ROOT / "scripts" / "render-workflows.py"
TIERS = {"large", "mid", "small"}
NAMES = {"feature", "bugfix", "docs", "upgrade", "backport", "ha-change", "ha-suggest", "ha-restore"}
USER_ONLY = {"push", "migrate", "run-tests", "local-test", "merge", "cleanup", "approve", "apply"}
CODE_WORKFLOWS = NAMES - {"docs", "ha-change", "ha-suggest", "ha-restore"}


def load():
    return yaml.safe_load((STANDARDS / "workflows.yml").read_text())


def known_skills(data):
    layers = json.loads((STANDARDS / "skills.json").read_text())["layers"]
    return {name for names in layers.values() for name in names} | set(data["external_skills"])


class WorkflowsTest(unittest.TestCase):
    def setUp(self):
        self.data = load()
        self.workflows = self.data["workflows"]

    def test_has_the_workflows(self):
        self.assertEqual(set(self.workflows), NAMES)

    def test_every_workflow_starts_with_check_env(self):
        for name, workflow in self.workflows.items():
            first = workflow["steps"][0]
            self.assertEqual(first["id"], "check-env", name)
            self.assertEqual(first["tier"], "small", name)

    def test_ha_change_reads_proposes_gets_approval_applies_then_verifies(self):
        steps = {s["id"]: s for s in self.workflows["ha-change"]["steps"]}
        ids = list(steps)
        order = ["read-state", "propose", "approve", "apply", "verify", "commit", "push"]
        self.assertEqual([i for i in ids if i in order], order)
        self.assertTrue(steps["approve"]["user_only"])
        self.assertTrue(steps["apply"]["user_only"])
        self.assertEqual(steps["propose"]["tier"], "large")

    def test_ha_suggest_reads_ranks_lets_the_user_pick_then_changes(self):
        steps = {s["id"]: s for s in self.workflows["ha-suggest"]["steps"]}
        order = ["inventory", "suggest", "approve", "change", "commit", "push"]
        self.assertEqual([i for i in steps if i in order], order)
        self.assertTrue(steps["approve"]["user_only"])
        self.assertEqual(steps["suggest"]["tier"], "large")
        self.assertIn("ha-suggest", steps["suggest"]["skills"])
        self.assertIn("T0", steps["inventory"]["do"])

    def test_ha_restore_drills_on_a_spare_instance_and_the_user_restores(self):
        steps = {s["id"]: s for s in self.workflows["ha-restore"]["steps"]}
        order = ["backup-state", "plan", "approve", "apply", "verify", "report", "commit", "push"]
        self.assertEqual([i for i in steps if i in order], order)
        self.assertTrue(steps["apply"]["user_only"])
        self.assertIn("never into the live one", steps["plan"]["do"])
        self.assertIn("never restores", steps["apply"]["do"])

    def test_check_env_runs_the_script(self):
        step = self.workflows["feature"]["steps"][0]
        self.assertIn("scripts/check-env.py", step["do"])

    def test_each_step_has_id_do_and_a_valid_tier(self):
        for name, workflow in self.workflows.items():
            ids = [s["id"] for s in workflow["steps"]]
            self.assertEqual(len(ids), len(set(ids)), name)
            for step in workflow["steps"]:
                self.assertTrue(step["do"], (name, step["id"]))
                if "tier" in step:
                    self.assertIn(step["tier"], TIERS, (name, step["id"]))
                else:
                    self.assertTrue(step.get("user_only"), (name, step["id"], "tier missing"))

    def test_every_step_names_an_agent_of_agents_yml_or_the_lead(self):
        agents = set(yaml.safe_load((STANDARDS / "agents.yml").read_text())["agents"]) | {"lead"}
        for name, workflow in self.workflows.items():
            for step in workflow["steps"]:
                if "tier" in step:
                    self.assertIn(step.get("agent"), agents, (name, step["id"]))
                else:
                    self.assertNotIn("agent", step, (name, step["id"]))

    def test_user_only_steps_are_exactly_the_ones_the_user_runs(self):
        for name, workflow in self.workflows.items():
            for step in workflow["steps"]:
                self.assertEqual(bool(step.get("user_only")), step["id"] in USER_ONLY, (name, step["id"]))

    def test_every_workflow_follows_issue_then_pr_then_merge_then_after_merge_then_cleanup(self):
        for name, workflow in self.workflows.items():
            ids = [s["id"] for s in workflow["steps"]]
            self.assertEqual(ids[1], "issue", name)
            self.assertEqual(ids[-5:], ["push", "pr", "merge", "after-merge", "cleanup"], name)
            self.assertLess(ids.index("commit"), ids.index("push"), name)

    def test_after_merge_updates_the_issues_and_asks_for_clear(self):
        for name, workflow in self.workflows.items():
            step = next(s for s in workflow["steps"] if s["id"] == "after-merge")
            self.assertFalse(step.get("user_only"), name)
            self.assertIn("scripts/after-merge.py", step["do"], name)
            self.assertIn("/clear", step["do"], name)
            self.assertIn("epic", step["do"], name)

    def test_merge_step_says_tests_first_then_ready_and_never_by_the_agent(self):
        for name, workflow in self.workflows.items():
            step = next(s for s in workflow["steps"] if s["id"] == "merge")
            self.assertIn("After the tests pass", step["do"], name)
            self.assertIn("marks the PR ready", step["do"], name)
            self.assertIn("never marks ready", step["do"], name)

    def test_pr_step_runs_the_preview_and_asks_before_creating(self):
        for name, workflow in self.workflows.items():
            step = next(s for s in workflow["steps"] if s["id"] == "pr")
            self.assertIn("scripts/pr-preview.py", step["do"], name)
            self.assertIn("anything else", step["do"], name)
            self.assertIn("--draft", step["do"], name)

    def test_cleanup_deletes_only_merged_branches_local_and_remote(self):
        for name, workflow in self.workflows.items():
            step = next(s for s in workflow["steps"] if s["id"] == "cleanup")
            self.assertIn("merged", step["do"], name)
            self.assertIn("local and remote", step["do"], name)
            self.assertIn("never", step["do"], name)

    def test_nothing_is_committed_before_the_issue_step(self):
        for name, workflow in self.workflows.items():
            ids = [s["id"] for s in workflow["steps"]]
            self.assertLess(ids.index("issue"), ids.index("commit"), name)

    def test_code_workflows_run_tests_and_review(self):
        for name in CODE_WORKFLOWS:
            ids = [s["id"] for s in self.workflows[name]["steps"]]
            self.assertIn("run-tests", ids, name)
            self.assertIn("review", ids, name)

    def test_skills_are_known(self):
        known = known_skills(self.data)
        for name, workflow in self.workflows.items():
            for step in workflow["steps"]:
                for skill in step.get("skills", []):
                    self.assertIn(skill, known, (name, step["id"]))

    def test_heavy_user_invoked_skills_never_load_in_a_step(self):
        heavy = {"deep-app-audit", "ship-it", "draft-security-advisory"}
        for name, workflow in self.workflows.items():
            for step in workflow["steps"]:
                self.assertFalse(heavy & set(step.get("skills", [])), (name, step["id"]))


class RenderTest(unittest.TestCase):
    def test_rendered_file_is_in_sync(self):
        result = subprocess.run([sys.executable, str(RENDER), "--check"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_rendered_file_names_every_workflow_and_step(self):
        text = (STANDARDS / "WORKFLOWS.md").read_text()
        for name, workflow in load()["workflows"].items():
            self.assertIn("## " + name, text)
            for step in workflow["steps"]:
                self.assertIn("`%s`" % step["id"], text)

    def test_agents_md_links_the_workflows(self):
        self.assertIn("standards/WORKFLOWS.md", (ROOT / "AGENTS.md").read_text())


if __name__ == "__main__":
    unittest.main()
