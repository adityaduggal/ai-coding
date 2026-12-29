"""Run the shell of .github/workflows/open-pr.yml against a temp repo and a fake gh."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "open-pr.yml"
TEMPLATE = "## Linked issue\n\nCloses #\n\n## Doc impact\n"
FAKE_GH = """#!/bin/sh
echo "$@" >> "$GHLOG"
if [ "$1 $2" = "pr list" ]; then
  case "$*" in *--draft*) printf "%s" "$DRAFTS" ;; *) printf "%s" "$PRS" ;; esac
fi
if [ "$1 $2" = "pr create" ]; then echo https://example.test/pull/5; fi
"""


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def workflow_script():
    """The `run:` block of the workflow, with its YAML indent removed."""
    block = WORKFLOW.read_text().split("run: |\n", 1)[1]
    return "\n".join(line[10:] for line in block.splitlines()) + "\n"


class LoopRunsTest(unittest.TestCase):
    """The loop pushes code that nobody has read yet (docs/specs/self-improving-loop.md, "Safety")."""

    def test_open_pr_skips_a_push_by_a_bot(self):
        job = yaml.safe_load(WORKFLOW.read_text())["jobs"]["open-pr"]
        self.assertEqual(job["if"], "${{ !endsWith(github.actor, '[bot]') }}")

    def test_ci_has_a_read_only_token_that_is_not_on_disk(self):
        ci = yaml.safe_load(WORKFLOW.with_name("ci.yml").read_text())
        self.assertEqual(ci["permissions"], {"contents": "read"})
        steps = ci["jobs"]["lint"]["steps"]
        checkouts = [step for step in steps if step.get("uses", "").startswith("actions/checkout@")]
        self.assertTrue(checkouts)
        for step in checkouts:
            self.assertIs(step["with"]["persist-credentials"], False)


class OpenPrWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        for args in (
            ("init", "-q"),
            ("symbolic-ref", "HEAD", "refs/heads/main"),
            ("config", "user.email", "t@e.c"),
            ("config", "user.name", "t"),
        ):
            git(self.repo, *args)
        (self.repo / ".github").mkdir()
        (self.repo / ".github" / "pull_request_template.md").write_text(TEMPLATE)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "chore: init")
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.repo, "checkout", "-q", "-b", "feat/12-x")
        for name, message in (("a", "feat: first"), ("b", "feat: second")):
            (self.repo / name).write_text(name)
            git(self.repo, "add", name)
            git(self.repo, "commit", "-qm", message)
        (base / "bin").mkdir()
        gh = base / "bin" / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        self.script = base / "run.sh"
        self.script.write_text(workflow_script())
        self.log = base / "log"

    def tearDown(self):
        self.tmp.cleanup()

    def run_job(self, prs, branch="feat/12-x", drafts=""):
        self.log.write_text("")
        env = dict(
            os.environ,
            PATH=f"{Path(self.tmp.name) / 'bin'}:{os.environ['PATH']}",
            GHLOG=str(self.log), RUNNER_TEMP=self.tmp.name, BRANCH=branch, BASE="main", PRS=prs, DRAFTS=drafts, GITHUB_ACTOR="me",
        )  # fmt: skip
        result = subprocess.run(
            ["bash", "-e", str(self.script)], cwd=self.repo, env=env, capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.log.read_text()

    def test_opens_a_draft_pr_with_title_issue_and_commits(self):
        calls = self.run_job("")
        self.assertIn("pr create --draft --base main --head feat/12-x --title feat: first", calls)
        body = (Path(self.tmp.name) / "body.md").read_text()
        self.assertIn("Closes #12\n", body)
        self.assertIn("- feat: first\n- feat: second", body)

    def test_every_issue_in_the_commit_subjects_gets_its_own_closes_keyword(self):
        (self.repo / "c").write_text("c")
        git(self.repo, "add", "c")
        git(self.repo, "commit", "-qm", "feat: third (#34)")
        (self.repo / "d").write_text("d")
        git(self.repo, "add", "d")
        git(self.repo, "commit", "-qm", "fix: fourth (#34) (#7)")
        self.run_job("")
        self.assertIn("Closes #12, closes #34, closes #7\n", (Path(self.tmp.name) / "body.md").read_text())

    def test_branch_without_issue_number_keeps_the_placeholder(self):
        git(self.repo, "checkout", "-q", "-b", "chore/no-issue")
        self.run_job("", branch="chore/no-issue")
        self.assertIn("Closes #\n", (Path(self.tmp.name) / "body.md").read_text())

    def test_another_open_draft_of_the_pusher_means_no_new_pr(self):
        self.assertNotIn("pr create", self.run_job("", drafts="9"))

    def test_existing_pr_in_any_state_is_left_alone(self):
        self.assertNotIn("pr create", self.run_job("7"))
