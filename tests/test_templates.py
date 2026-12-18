import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMS = ROOT / ".github" / "ISSUE_TEMPLATE"
LABELS = re.findall(r'^- name: "(.+)"$', (ROOT / "standards" / "labels.yml").read_text(), re.M)
FORM_LABEL = {"bug": "type:bug", "feature": "type:feature", "skill-request": "area:skills"}


class IssueFormsTest(unittest.TestCase):
    def test_forms_have_required_keys(self):
        for name in FORM_LABEL:
            text = (FORMS / f"{name}.yml").read_text()
            for key in ("name:", "description:", "body:", "labels:", "type: textarea"):
                self.assertIn(key, text, f"{name}: {key}")
            self.assertRegex(text, r"required: true", name)

    def test_forms_set_a_label_that_exists(self):
        for name, label in FORM_LABEL.items():
            text = (FORMS / f"{name}.yml").read_text()
            self.assertIn(label, text, name)
            self.assertIn(label, LABELS)

    def test_config_disables_blank_issues(self):
        self.assertIn("blank_issues_enabled: false", (FORMS / "config.yml").read_text())


class PullRequestTemplateTest(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / ".github" / "pull_request_template.md").read_text()

    def test_sections(self):
        for heading in ("## Linked issue", "## Test evidence", "## Doc impact"):
            self.assertIn(heading, self.text)

    def test_doc_impact_checkbox(self):
        self.assertRegex(self.text, r"- \[ \] .*no-docs-needed")

    def test_points_to_the_commit_standard(self):
        self.assertIn("standards/GIT-STANDARDS.md", self.text)


if __name__ == "__main__":
    unittest.main()
