import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def standard_types():
    text = (ROOT / "standards" / "GIT-STANDARDS.md").read_text()
    block = re.search(r"^## Commit types\n(.*?)(?=^## )", text, re.S | re.M).group(1)
    return sorted(re.findall(r"^- `(\w+)`", block, re.M))


class CommitlintConfigTest(unittest.TestCase):
    def test_config_types_match_standard(self):
        text = (ROOT / "commitlint.config.js").read_text()
        block = re.search(r'"type-enum":\s*\[(.*?)\n\t\t\],', text, re.S).group(1)
        self.assertEqual(sorted(re.findall(r'"(\w+)"', block)[1:]), standard_types())

    def test_config_follows_frappe_rules(self):
        text = (ROOT / "commitlint.config.js").read_text()
        for rule in ("subject-empty", "type-case", "type-empty"):
            self.assertIn(rule, text)

    def test_config_needs_no_package_outside_the_hook(self):
        # The hook env cannot resolve a preset from the repo folder (Node 26).
        self.assertNotIn("parserPreset", (ROOT / "commitlint.config.js").read_text())
        self.assertNotIn("additional_dependencies", (ROOT / ".pre-commit-config.yaml").read_text())

    def run_hook(self, message):
        # The hook has pass_filenames: false. It reads <git dir>/COMMIT_EDITMSG.
        git_dir = subprocess.run(
            ["git", "rev-parse", "--absolute-git-dir"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip()
        path = Path(git_dir) / "COMMIT_EDITMSG"
        saved = path.read_text() if path.is_file() else None
        path.write_text(message)
        try:
            return subprocess.run(
                [
                    "pre-commit",
                    "run",
                    "commitlint",
                    "--hook-stage",
                    "commit-msg",
                    "--commit-msg-filename",
                    str(path),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=300,
            )
        finally:
            if saved is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(saved)

    @unittest.skipUnless(shutil.which("pre-commit"), "pre-commit is not installed")
    def test_hook_accepts_a_valid_and_rejects_a_wrong_message(self):
        # Run from any checkout or worktree: no node_modules link is needed.
        self.assertEqual(self.run_hook("feat: add a thing (#1)\n").returncode, 0)
        self.assertNotEqual(self.run_hook("added a thing\n").returncode, 0)

    def test_precommit_has_commitlint_hook(self):
        text = (ROOT / ".pre-commit-config.yaml").read_text()
        self.assertIn("alessandrojcm/commitlint-pre-commit-hook", text)
        self.assertIn("rev: v9.23.0", text)
        self.assertIn("stages: [commit-msg]", text)

    def test_workflow_checks_commits_and_pr_title(self):
        text = (ROOT / ".github" / "workflows" / "commit-format.yml").read_text()
        self.assertIn("npx commitlint", text)
        self.assertIn("amannn/action-semantic-pull-request", text)
        for kind in standard_types():
            self.assertIn(kind, text)


if __name__ == "__main__":
    unittest.main()
