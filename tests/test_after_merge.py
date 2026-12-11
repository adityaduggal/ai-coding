import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "after-merge.py"
FAKE_GH = """#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
kind, number = args[0], args[2]
path = os.path.join(os.environ["FAKE_GH_DIR"], "%s-%s.json" % (kind, number))
if not os.path.exists(path):
	sys.stderr.write("not found\\n")
	sys.exit(1)
sys.stdout.write(open(path).read())
"""


def issue(number, title, state="OPEN", labels=(), body=""):
	return {"number": number, "title": title, "state": state, "labels": [{"name": n} for n in labels], "body": body, "url": "https://github.com/o/r/issues/%d" % number}


class AfterMergeTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.dir = Path(self.tmp.name)
		gh = self.dir / "gh"
		gh.write_text(FAKE_GH)
		gh.chmod(0o755)
		self.put("pr", 84, {
			"number": 84, "title": "feat: session rules (#83)", "state": "MERGED", "mergedAt": "2026-12-11T01:11:01Z",
			"mergeCommit": {"oid": "6e5b15a1234"}, "url": "https://github.com/o/r/pull/84",
			"body": "Closes #83\n\nRefs #34 and #30. Also see #999.",
			"closingIssuesReferences": [{"number": 83}],
		})
		self.put("issue", 83, issue(83, "Add session rules", "CLOSED", ["type:feature"], "- [x] a\n- [x] b\n\nRefs #34, #50"))
		self.put("issue", 34, issue(34, "Epic: Workflows", "OPEN", ["type:epic"], "- [ ] one\n  - [ ] nested\n- [x] done"))
		self.put("issue", 30, issue(30, "Write env.md", "OPEN", ["type:feature"], "- [ ] list\n- [ ] note"))
		self.put("issue", 50, issue(50, "Add check-env", "OPEN", ["type:feature"], "- [ ] one"))

	def tearDown(self):
		self.tmp.cleanup()

	def put(self, kind, number, data):
		(self.dir / ("%s-%d.json" % (kind, number))).write_text(json.dumps(data))

	def run_script(self, *args):
		env = dict(os.environ, FIND_GH=str(self.dir / "gh"), AFTER_MERGE_GH=str(self.dir / "gh"), FAKE_GH_DIR=str(self.dir))
		return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)

	def test_lists_each_linked_issue_with_state_and_open_tasks(self):
		result = self.run_script("84")
		self.assertEqual(result.returncode, 0, result.stderr)
		out = result.stdout
		self.assertIn("PR #84 merged", out)
		self.assertIn("#83 closed (closes)", out)
		self.assertIn("open tasks: 0", out)
		self.assertIn("#30 open (refs)", out)
		self.assertIn("open tasks: 2", out)

	def test_unknown_references_are_skipped(self):
		self.assertNotIn("#999", self.run_script("84").stdout)

	def test_epic_is_marked_and_a_parent_epic_of_a_linked_issue_is_found(self):
		out = self.run_script("84").stdout
		self.assertIn("#34 open (refs, epic)", out)
		self.assertEqual(out.count("#34 open"), 1)

	def test_nested_unchecked_tasks_are_counted(self):
		self.assertIn("open tasks: 2", self.run_script("84").stdout.split("#34 open")[1].splitlines()[0])

	def test_parent_epic_found_only_through_the_issue_body_is_listed(self):
		self.put("pr", 84, {
			"number": 84, "title": "feat: x", "state": "MERGED", "mergedAt": "2026-12-11T01:11:01Z",
			"mergeCommit": {"oid": "abc"}, "url": "u", "body": "Closes #83", "closingIssuesReferences": [{"number": 83}],
		})
		out = self.run_script("84").stdout
		self.assertIn("#34 open (epic of #83, epic)", out)

	def test_prints_what_to_do_and_asks_for_clear_last(self):
		lines = self.run_script("84").stdout.strip().splitlines()
		text = "\n".join(lines)
		self.assertIn("gh issue comment", text)
		self.assertIn("tick", text)
		self.assertIn("epic", text.lower())
		self.assertIn("/clear", lines[-1])

	def test_not_merged_exits_1(self):
		self.put("pr", 85, {"number": 85, "title": "t", "state": "OPEN", "mergedAt": None, "mergeCommit": None, "url": "u", "body": "", "closingIssuesReferences": []})
		result = self.run_script("85")
		self.assertEqual(result.returncode, 1)
		self.assertIn("not merged", result.stdout)

	def test_unknown_pr_exits_2(self):
		self.assertEqual(self.run_script("999").returncode, 2)

	def test_no_argument_exits_2(self):
		self.assertEqual(self.run_script().returncode, 2)


if __name__ == "__main__":
	unittest.main()
