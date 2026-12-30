import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "guard.py"
LABELS = "repos/o/r/issues/5/labels"


class ApprovedLabelTest(unittest.TestCase):
    """Only the owner adds the label `approved`, on the GitHub website (#207)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def denied(self, command, tool="Bash"):
        event = {"tool_name": tool, "tool_input": {"command": command}, "cwd": self.tmp.name}
        done = subprocess.run(
            [sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True, text=True
        )
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return "owner-approves" in done.stdout

    def test_github_and_browser_tools(self):
        for tool, tool_input, denied in (
            ("mcp__github__add_issue_labels", {"labels": ["approved"]}, True),
            ("mcp__github__add_issue_labels", {"labels": ["area:git"]}, False),
            ("mcp__claude-in-chrome__navigate", {"url": "https://github.com/o/r/issues/5"}, True),
            ("mcp__claude-in-chrome__navigate", {"url": "https://docs.github.io/x"}, False),
        ):
            with self.subTest(tool=tool, tool_input=tool_input):
                event = {"tool_name": tool, "tool_input": tool_input, "cwd": self.tmp.name}
                done = subprocess.run(
                    [sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True, text=True
                )
                self.assertEqual("owner-approves" in done.stdout, denied, done.stdout + done.stderr)

    def assert_denied(self, *commands):
        for command in commands:
            with self.subTest(command):
                self.assertTrue(self.denied(command))

    def assert_allowed(self, *commands):
        for command in commands:
            with self.subTest(command):
                self.assertFalse(self.denied(command))

    def test_gh_issue_with_the_label_is_denied(self):
        self.assert_denied(
            "gh issue edit 5 --add-label approved",
            "gh issue edit 5 --add-label=approved",
            "gh issue edit 5 --add-label 'area:agents, Approved'",
            "gh -R o/r issue edit 5 --add-label approved",
            "gh issue create --title t --label approved",
            "gh issue create -t t -l approved",
            "gh issue create -t t -lapproved",
            "gh pr edit 5 --add-label approved",
        )

    def test_wrappers_do_not_hide_the_label(self):
        self.assert_denied(
            "timeout 30 gh issue edit 5 --add-label approved",
            "rtk gh issue edit 5 --add-label approved",
            "/usr/bin/gh issue edit 5 --add-label approved",
            "bash -c 'gh issue edit 5 --add-label approved'",
            "echo 5 | xargs -I{} gh issue edit {} --add-label approved",
            "git status && gh issue edit 5 --add-label approved",
        )
        self.assertTrue(self.denied("gh.exe issue edit 5 --add-label approved", tool="PowerShell"))

    def test_a_label_that_the_guard_cannot_read_is_denied(self):
        self.assert_denied('gh issue edit 5 --add-label "$L"', 'gh issue edit 5 --add-label "`cat l`"')

    def test_gh_api_with_the_label_is_denied(self):
        self.assert_denied(
            "gh api %s -f 'labels[]=approved'" % LABELS,
            "gh api -X POST /%s --field labels[]=approved" % LABELS,
            "gh api -X PATCH repos/o/r/issues/5 -f labels[]=approved",
            "gh api repos/o/r/issues -f title=t -f labels[]=approved",
            "gh api repos/o/r/issues/$N/labels -f labels[]=approved",
            'gh api graphql -f query=\'mutation{addLabelsToLabelable(input:{labelableId:"a",labelIds:["b"]}){clientMutationId}}\'',
        )

    def test_gh_api_with_a_file_is_read(self):
        (self.dir / "bad.json").write_text('{"labels": ["approved"]}')
        (self.dir / "list.json").write_text('["approved"]')
        (self.dir / "good.json").write_text('{"labels": ["area:agents"], "body": "approved"}')
        self.assert_denied(
            "gh api %s --input bad.json" % LABELS,
            "gh api %s --input list.json" % LABELS,
            "gh api %s --input missing.json" % LABELS,
            "echo '[]' | gh api %s --input -" % LABELS,
        )
        self.assert_allowed("gh api %s --input good.json" % LABELS)

    def test_curl_to_the_github_api_is_denied(self):
        url = "https://api.github.com/" + LABELS
        self.assert_denied(
            'curl -X POST %s -d \'{"labels":["approved"]}\'' % url,
            "curl %s --data @missing.json" % url,
        )
        self.assert_allowed("curl %s" % url, "curl -d approved https://example.com/labels")

    def test_a_repo_flag_after_the_command_does_not_hide_the_label(self):
        self.assert_denied(
            "gh issue -R o/r edit 5 --add-label approved",
            "gh issue --repo=o/r edit 5 --add-label approved",
        )

    def test_a_rename_of_a_label_is_denied(self):
        self.assert_denied(
            "gh label edit area:agents --name approved",
            "gh api -X PATCH repos/o/r/labels/area:agents -f new_name=approved",
        )
        self.assert_allowed("gh label edit old --name new")

    def test_an_alias_and_the_token_are_denied(self):
        self.assert_denied(
            "gh alias set x 'issue edit --add-label approved'",
            "gh alias set x 'api -X POST'",
            "gh alias import a.yml",
            "gh auth token",
            "gh auth status --show-token",
            "cat ~/.config/gh/hosts.yml",
            "git credential fill",
        )
        self.assert_allowed("gh alias set co 'repo clone'", "gh auth status", "git status")

    def test_other_clients_and_inline_code_are_denied(self):
        url = "https://api.github.com/" + LABELS
        self.assert_denied(
            'curl $URL -d \'{"labels":["approved"]}\'',
            "wget --post-data approved %s" % url,
            "http POST %s labels:='[\"approved\"]'" % url,
            "python3 -c 'import os; os.system(\"gh issue edit 5 --add-label approved\")'",
            'node -e \'fetch("%s", {body: "approved"})\'' % url,
        )
        self.assert_allowed("python3 scripts/approved-pr.py merge 5", "python3 scripts/loop-approval.py")

    def test_reading_removing_and_other_labels_are_allowed(self):
        self.assert_allowed(
            "gh issue list --label approved",
            "gh issue edit 5 --remove-label approved",
            "gh issue edit 5 --add-label area:agents",
            "gh issue edit 5 --body 'approved --add-label'",
            "gh issue comment 5 --body 'the plan is approved'",
            "gh pr comment 5 --body approved",
            "gh label create approved",
            "gh api -X DELETE %s/approved" % LABELS,
            "gh api -X GET repos/o/r/issues -f labels=approved",
            "gh api repos/o/r/issues/5/comments -f body=approved",
            "gh api graphql -f query='{viewer{login}}'",
            "grep -rn approved docs",
        )


if __name__ == "__main__":
    unittest.main()
