import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "gh-ruleset.py"
REAL_FILE = ROOT / "standards" / "ruleset.json"

# Fake gh: logs each call and its stdin. `api repos/o/r/rulesets` lists $GH_LIST.
FAKE_GH = """#!/usr/bin/env bash
(IFS="|"; echo "$*") >> "$GH_LOG"
if [[ "$*" == "api repos/o/r/rulesets" ]]; then echo "$GH_LIST"; exit 0; fi
if [[ "$*" == *"--input -"* ]]; then cat > "$GH_BODY"; fi
"""


class GhRulesetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        fake = self.dir / "bin" / "gh"
        fake.parent.mkdir()
        fake.write_text(FAKE_GH)
        fake.chmod(0o755)
        self.log = self.dir / "gh.log"
        self.body = self.dir / "body.json"

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args, existing="[]"):
        env = dict(os.environ)
        env["PATH"] = f"{self.dir / 'bin'}:{env['PATH']}"
        env.update(GH_LOG=str(self.log), GH_BODY=str(self.body), GH_LIST=existing)
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_creates_when_missing(self):
        result = self.run_script("o/r", "master")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls()[-1], "api|-X|POST|repos/o/r/rulesets|--input|-")
        body = json.loads(self.body.read_text())
        self.assertEqual(body["conditions"]["ref_name"]["include"], ["refs/heads/master"])

    def test_updates_the_ruleset_with_the_same_name(self):
        name = json.loads(REAL_FILE.read_text())["name"]
        existing = json.dumps([{"id": 7, "name": "other"}, {"id": 9, "name": name}])
        self.run_script("o/r", "master", existing=existing)
        self.assertEqual(self.calls()[-1], "api|-X|PUT|repos/o/r/rulesets/9|--input|-")

    def test_several_branches(self):
        self.run_script("o/r", "version-13", "version-13-hotfix")
        include = json.loads(self.body.read_text())["conditions"]["ref_name"]["include"]
        self.assertEqual(include, ["refs/heads/version-13", "refs/heads/version-13-hotfix"])

    def test_dry_run_calls_nothing(self):
        result = self.run_script("--dry-run", "o/r", "master")
        self.assertEqual(self.calls(), [])
        self.assertIn("refs/heads/master", result.stdout)

    def test_bad_args_are_an_error(self):
        self.assertEqual(self.run_script().returncode, 2)
        self.assertEqual(self.run_script("o/r").returncode, 2)
        self.assertEqual(self.run_script("master", "o/r").returncode, 2)

    def test_real_file_blocks_force_push_delete_and_needs_pr_lint_and_pre_commit(self):
        rules = {r["type"]: r for r in json.loads(REAL_FILE.read_text())["rules"]}
        self.assertTrue({"deletion", "non_fast_forward", "pull_request"} <= set(rules))
        checks = rules["required_status_checks"]["parameters"]["required_status_checks"]
        self.assertEqual(checks, [{"context": "lint"}, {"context": "pre-commit / run"}])

    def test_admin_bypass_only_through_a_pull_request(self):
        actors = json.loads(REAL_FILE.read_text())["bypass_actors"]
        self.assertTrue(all(a["bypass_mode"] == "pull_request" for a in actors))


if __name__ == "__main__":
    unittest.main()
