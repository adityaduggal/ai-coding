import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "standards" / "home-assistant" / "base"

GOOD = """\
homeassistant:
  name: Home
  latitude: !secret home_lat
automation: !include automations.yaml
light: !include_dir_merge_list lights/
script:
  night:
    sequence:
      - service: light.turn_off
        data:
          entity_id: all
sensor:
  - platform: template
    state: on
"""


def hooks(config):
    return {h["id"]: h for repo in config["repos"] for h in repo["hooks"]}


class BaseConfigTest(unittest.TestCase):
    """The lint config of the type lets !secret and !include through (issue #178)."""

    def setUp(self):
        self.config = yaml.safe_load((BASE / ".pre-commit-config.yaml").read_text())
        self.hooks = hooks(self.config)

    def test_has_the_common_hooks(self):
        for name in ("gitleaks", "no-commit-to-branch", "check-merge-conflict", "commitlint", "yamllint"):
            self.assertIn(name, self.hooks)

    def test_check_yaml_is_not_used(self):
        # check-yaml fails on !secret and !include.
        self.assertNotIn("check-yaml", self.hooks)

    def test_the_base_branch_is_main(self):
        self.assertEqual(self.hooks["no-commit-to-branch"]["args"], ["--branch", "main"])

    def test_yamllint_reads_the_rules_of_the_type(self):
        self.assertIn(".yamllint", self.hooks["yamllint"]["args"])

    def test_commit_hooks_are_installed(self):
        self.assertEqual(self.config["default_install_hook_types"], ["pre-commit", "commit-msg"])

    def test_secret_files_are_blocked(self):
        self.assertIn("forbid-secret-files", self.hooks)

    def test_hook_repos_are_pinned_to_a_tag(self):
        for repo in self.config["repos"]:
            if repo["repo"] != "local":
                self.assertRegex(repo["rev"], r"^v\d")


class LintersJsonTest(unittest.TestCase):
    def setUp(self):
        self.extensions = json.loads((ROOT / "standards" / "linters.json").read_text())["extensions"]

    def test_yaml_files_accept_yamllint(self):
        self.assertIn("yamllint", self.extensions[".yaml"])
        self.assertIn("yamllint", self.extensions[".yml"])

    def test_check_yaml_stays_for_frappe_repos(self):
        self.assertIn("check-yaml", self.extensions[".yaml"])


@unittest.skipUnless(importlib.util.find_spec("yamllint"), "yamllint is not installed")
class YamllintTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        shutil.copy(BASE / ".yamllint", self.dir / ".yamllint")

    def tearDown(self):
        self.tmp.cleanup()

    def lint(self, text):
        (self.dir / "a.yaml").write_text(text)
        return subprocess.run(
            [sys.executable, "-m", "yamllint", "--strict", "-c", ".yamllint", "a.yaml"],
            cwd=self.dir,
            capture_output=True,
            text=True,
        )

    def test_good_secret_and_include_files_pass(self):
        result = self.lint(GOOD)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_a_duplicate_key_fails(self):
        result = self.lint("automation:\n  - alias: a\n    alias: b\n")
        self.assertNotEqual(result.returncode, 0)

    def test_a_tab_fails(self):
        result = self.lint("light:\n\t- platform: x\n")
        self.assertNotEqual(result.returncode, 0)

    def test_bad_indent_fails(self):
        result = self.lint("light:\n    platform: x\n  bad: 1\n")
        self.assertNotEqual(result.returncode, 0)

    def test_the_plain_check_yaml_parser_fails_on_the_tags(self):
        # This is why the type does not use check-yaml.
        with self.assertRaises(yaml.YAMLError):
            yaml.safe_load("a: !secret b\n")


if __name__ == "__main__":
    sys.exit(unittest.main())
