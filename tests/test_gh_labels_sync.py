import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "gh-labels-sync.sh"
REAL_FILE = ROOT / "standards" / "labels.yml"

# Labels in ai-coding before the sync script existed. None may be lost.
EXISTING = """accessibility bug documentation duplicate enhancement|good first issue|help wanted
invalid question wontfix setup type:epic type:feature type:chore type:docs area:agents
area:git area:lint area:versioning area:env area:workflow area:docs area:skills area:tokens
area:security app:rigpl-erpnext app:rohit-common frappe:v13 frappe:v14 frappe:v15 frappe:v16
size:S size:M size:L"""

FIXTURE = """- name: "type:bug"
  color: "d73a4a"
  description: "Area: git, hooks"
- name: "size:S"
  color: "e6f4ea"
  description: "Up to half a day"
"""


def existing_names():
    names = []
    for chunk in EXISTING.replace("\n", " ").split("|"):
        names.append(chunk)
    return (
        " ".join(names)
        .replace("good first issue", "good_first_issue")
        .replace("help wanted", "help_wanted")
        .split()
    )


class LabelsSyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.log = self.dir / "gh.log"
        fake = self.dir / "bin" / "gh"
        fake.parent.mkdir()
        fake.write_text('#!/usr/bin/env bash\n(IFS="|"; echo "$*") >> "$GH_LOG"\n')
        fake.chmod(0o755)
        (self.dir / "labels.yml").write_text(FIXTURE)

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args, labels=None):
        env = dict(os.environ)
        env["PATH"] = f"{self.dir / 'bin'}:{env['PATH']}"
        env["GH_LOG"] = str(self.log)
        env["LABELS_FILE"] = str(labels or self.dir / "labels.yml")
        return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_creates_each_label_with_force(self):
        result = self.run_script("o/r")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.calls(),
            [
                "label|create|type:bug|--repo|o/r|--color|d73a4a|--description|Area: git, hooks|--force",
                "label|create|size:S|--repo|o/r|--color|e6f4ea|--description|Up to half a day|--force",
            ],
        )

    def test_the_standard_has_the_four_priority_labels(self):
        text = REAL_FILE.read_text()
        for level in range(4):
            self.assertIn('- name: "priority:P%d"' % level, text)

    def test_never_deletes(self):
        self.run_script("o/r")
        self.assertFalse([c for c in self.calls() if "delete" in c])

    def test_runs_for_every_repo_and_twice_gives_same_calls(self):
        self.run_script("a/x", "b/y")
        first = self.calls()
        self.assertEqual(len(first), 4)
        self.log.unlink()
        self.run_script("a/x", "b/y")
        self.assertEqual(self.calls(), first)

    def test_dry_run_calls_nothing(self):
        result = self.run_script("--dry-run", "o/r")
        self.assertEqual(self.calls(), [])
        self.assertIn("type:bug", result.stdout)

    def test_no_repo_is_an_error(self):
        self.assertNotEqual(self.run_script().returncode, 0)

    def test_real_file_keeps_existing_labels(self):
        names = re.findall(r'^- name: "(.+)"$', REAL_FILE.read_text(), re.M)
        wanted = [n.replace("_", " ") for n in existing_names()]
        self.assertEqual([n for n in wanted if n not in names], [])

    def test_real_file_has_no_duplicates_and_valid_colors(self):
        text = REAL_FILE.read_text()
        names = re.findall(r'^- name: "(.+)"$', text, re.M)
        self.assertEqual(len(names), len(set(names)))
        colors = re.findall(r'^  color: "(.+)"$', text, re.M)
        self.assertEqual(len(colors), len(names))
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{6}", c) for c in colors))


if __name__ == "__main__":
    unittest.main()
