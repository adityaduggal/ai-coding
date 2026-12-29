import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "find-existing.py"
RESULTS = [
    {
        "fullName": "a/small",
        "stargazersCount": 12,
        "description": "small tool",
        "pushedAt": "2026-01-02T00:00:00Z",
        "url": "https://github.com/a/small",
    },
    {
        "fullName": "b/big",
        "stargazersCount": 54000,
        "description": "big tool",
        "pushedAt": "2026-11-02T00:00:00Z",
        "url": "https://github.com/b/big",
    },
    {
        "fullName": "c/mid",
        "stargazersCount": 900,
        "description": None,
        "pushedAt": "2025-05-05T00:00:00Z",
        "url": "https://github.com/c/mid",
    },
]


class FindExistingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gh = Path(self.tmp.name) / "gh"
        self.args_file = Path(self.tmp.name) / "args"

    def tearDown(self):
        self.tmp.cleanup()

    def fake_gh(self, payload, code=0):
        data = Path(self.tmp.name) / "data.json"
        data.write_text(json.dumps(payload))
        self.gh.write_text(
            "#!/bin/sh\necho \"$@\" > '%s'\ncat '%s'\nexit %d\n" % (self.args_file, data, code)
        )
        self.gh.chmod(0o755)

    def run_script(self, *args):
        env = dict(os.environ, FIND_EXISTING_GH=str(self.gh))
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)

    def test_lists_the_most_starred_first(self):
        self.fake_gh(RESULTS)
        lines = self.run_script("frappe", "skill").stdout.strip().splitlines()
        self.assertIn("b/big", lines[0])
        self.assertIn("54000", lines[0])
        self.assertIn("c/mid", lines[1])
        self.assertIn("a/small", lines[2])

    def test_non_ascii_output_under_a_narrow_code_page(self):
        self.fake_gh([])
        data = Path(self.tmp.name) / "data.json"
        data.write_text(
            json.dumps([dict(RESULTS[0], description="big \u2014 tool")], ensure_ascii=False), "utf-8"
        )
        env = dict(
            os.environ, FIND_EXISTING_GH=str(self.gh), LC_ALL="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0"
        )
        env.pop("PYTHONIOENCODING", None)
        result = subprocess.run([sys.executable, str(SCRIPT), "x"], capture_output=True, env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(b"a/small", result.stdout)

    def test_searches_by_stars_with_the_keywords(self):
        self.fake_gh(RESULTS)
        self.run_script("frappe", "skill", "--limit", "5")
        args = self.args_file.read_text()
        self.assertIn("search repos frappe skill", args)
        self.assertIn("--sort stars", args)
        self.assertIn("--limit 5", args)

    def test_shows_the_last_push_so_a_dead_repo_is_visible(self):
        self.fake_gh(RESULTS)
        self.assertIn("2026-11-02", self.run_script("x").stdout)

    def test_ends_with_the_rule(self):
        self.fake_gh(RESULTS)
        self.assertIn("rules/reuse-first.md", self.run_script("x").stdout.strip().splitlines()[-1])

    def test_no_result_says_so_and_exits_1(self):
        self.fake_gh([])
        result = self.run_script("zzz")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no repo found", result.stdout)

    def test_gh_failure_exits_2(self):
        self.fake_gh([], code=1)
        self.assertEqual(self.run_script("x").returncode, 2)

    def test_missing_gh_exits_2(self):
        result = self.run_script("x")
        self.assertEqual(result.returncode, 2)

    def test_no_keywords_is_an_error(self):
        self.fake_gh(RESULTS)
        self.assertEqual(self.run_script().returncode, 2)


if __name__ == "__main__":
    unittest.main()
