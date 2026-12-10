import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import layers  # noqa: E402

SCRIPT = ROOT / "scripts" / "sync-skills.py"
CONFIG = {"types": {"frappe-app": {"detect_any": ["*/hooks.py"], "version": {"env": "FRAPPE_MAJOR", "branch_pattern": "^version-(\\d+)"}}}}


def git(cwd, *args):
	subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class LayersTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.repo = Path(self.tmp.name)
		git(self.repo, "init", "-q")
		git(self.repo, "symbolic-ref", "HEAD", "refs/heads/version-14")

	def tearDown(self):
		self.tmp.cleanup()

	def test_plain_repo_is_global_only(self):
		self.assertEqual(layers.resolve(self.repo, CONFIG), ["global"])

	def test_frappe_app_version_from_branch(self):
		(self.repo / "app").mkdir()
		(self.repo / "app" / "hooks.py").write_text("")
		self.assertEqual(layers.resolve(self.repo, CONFIG), ["global", "frappe-app", "frappe-app:14"])

	def test_env_file_wins_over_branch(self):
		(self.repo / "app").mkdir()
		(self.repo / "app" / "hooks.py").write_text("")
		(self.repo / ".env").write_text("FRAPPE_MAJOR=13\n")
		self.assertEqual(layers.resolve(self.repo, CONFIG)[-1], "frappe-app:13")

	def test_detached_head_uses_ci_base_ref(self):
		(self.repo / "app").mkdir()
		(self.repo / "app" / "hooks.py").write_text("")
		git(self.repo, "symbolic-ref", "HEAD", "refs/heads/feat/x")
		os.environ["GITHUB_BASE_REF"] = "version-15"
		try:
			self.assertEqual(layers.resolve(self.repo, CONFIG)[-1], "frappe-app:15")
		finally:
			del os.environ["GITHUB_BASE_REF"]

	def test_security_jobs_follow_layers(self):
		self.assertNotIn("semgrep-frappe", layers.enabled_jobs(self.repo))
		(self.repo / "app").mkdir()
		(self.repo / "app" / "hooks.py").write_text("")
		self.assertIn("semgrep-frappe", layers.enabled_jobs(self.repo))
		self.assertIn("pii-scan", layers.enabled_jobs(self.repo))


class SyncSkillsTest(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		base = Path(self.tmp.name)
		self.home = base / "home"
		self.store = self.home / ".agents" / "skills"
		for name in ("code-style", "frappe-app-dev", "frappe-code-review"):
			(self.store / name).mkdir(parents=True)
			(self.store / name / "SKILL.md").write_text(f"---\nname: {name}\n---\n")
		self.repo = base / "app_repo"
		self.repo.mkdir()
		git(self.repo, "init", "-q")
		git(self.repo, "symbolic-ref", "HEAD", "refs/heads/version-13")
		(self.repo / "app").mkdir()
		(self.repo / "app" / "hooks.py").write_text("")

	def tearDown(self):
		self.tmp.cleanup()

	def run_sync(self, *args):
		env = dict(os.environ, HOME=str(self.home))
		env.pop("FRAPPE_MAJOR", None)
		return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)

	def test_repo_gets_type_skills_and_exclude_entries(self):
		self.assertEqual(self.run_sync(str(self.repo)).returncode, 0)
		link = self.repo / ".claude" / "skills" / "frappe-app-dev"
		self.assertTrue(link.is_symlink())
		self.assertTrue((self.repo / ".agents" / "skills" / "frappe-code-review").is_symlink())
		self.assertFalse((self.repo / ".claude" / "skills" / "code-style").exists())
		exclude = (self.repo / ".git" / "info" / "exclude").read_text()
		self.assertIn("/.claude/skills/frappe-app-dev", exclude)
		status = subprocess.run(["git", "status", "--porcelain"], cwd=self.repo, capture_output=True, text=True).stdout
		self.assertNotIn(".claude", status)

	def test_check_reports_then_passes(self):
		self.assertEqual(self.run_sync(str(self.repo), "--check").returncode, 1)
		self.run_sync(str(self.repo))
		self.assertEqual(self.run_sync(str(self.repo), "--check").returncode, 0)

	def test_global_removes_type_links_and_keeps_real_dirs(self):
		target = self.home / ".claude" / "skills"
		target.mkdir(parents=True)
		(target / "frappe-app-dev").symlink_to(self.store / "frappe-app-dev")
		(target / "my-own-skill").mkdir()
		self.run_sync("--global")
		self.assertFalse((target / "frappe-app-dev").exists())
		self.assertTrue((target / "code-style").is_symlink())
		self.assertTrue((target / "my-own-skill").is_dir())

	def test_missing_skill_is_reported(self):
		result = self.run_sync(str(self.repo))
		self.assertIn("fix-issue is not in", result.stdout)


if __name__ == "__main__":
	unittest.main()
