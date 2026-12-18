import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STANDARD = ROOT / "standards" / "GIT-STANDARDS.md"
TYPES = "build chore ci docs feat fix perf refactor revert style test".split()


def section(text, heading):
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return match.group(1) if match else ""


class GitStandardsTest(unittest.TestCase):
    def setUp(self):
        self.text = STANDARD.read_text()

    def test_lists_all_eleven_types(self):
        found = re.findall(r"^- `(\w+)`", section(self.text, "Commit types"), re.M)
        self.assertEqual(sorted(found), sorted(TYPES))

    def test_has_required_sections(self):
        for heading in ("Commit types", "Atomic commits", "Branches", "Unformatted files"):
            self.assertTrue(section(self.text, heading).strip(), heading)

    def test_agents_md_links_standard(self):
        self.assertIn("standards/GIT-STANDARDS.md", (ROOT / "AGENTS.md").read_text())

    def test_version_12_frozen(self):
        self.assertRegex(self.text, r"version-12.*frozen|frozen.*version-12")


if __name__ == "__main__":
    unittest.main()
