import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import layers  # noqa: E402

SCRIPT = ROOT / "scripts" / "sync-skills.py"
CONFIG = {
    "types": {
        "frappe-app": {
            "detect_any": ["*/hooks.py"],
            "version": {"env": "FRAPPE_MAJOR", "branch_pattern": "^version-(\\d+)"},
        }
    }
}


def plain(path):
    """A link target without the \\\\?\\ prefix that Windows adds."""
    return path[4:] if path.startswith("\\\\?\\") else path


def load_script():
    spec = importlib.util.spec_from_file_location("sync_skills", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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

    def test_home_assistant_repo_gets_its_layer_from_configuration_yaml(self):
        self.assertNotIn("home-assistant", layers.resolve(self.repo))
        (self.repo / "configuration.yaml").write_text("")
        self.assertEqual(layers.resolve(self.repo), ["global", "home-assistant"])

    def test_manifest_type_adds_the_layer_without_files_and_without_duplicates(self):
        (self.repo / "ai-coding.json").write_text(json.dumps({"type": "home-assistant"}))
        self.assertEqual(layers.resolve(self.repo), ["global", "home-assistant"])
        (self.repo / "configuration.yaml").write_text("")
        self.assertEqual(layers.resolve(self.repo), ["global", "home-assistant"])

    def test_manifest_type_unknown_or_broken_is_ignored(self):
        (self.repo / "ai-coding.json").write_text(json.dumps({"type": "nope"}))
        self.assertEqual(layers.resolve(self.repo), ["global"])
        (self.repo / "ai-coding.json").write_text("{not json")
        self.assertEqual(layers.resolve(self.repo), ["global"])

    def test_security_jobs_follow_layers(self):
        self.assertNotIn("semgrep-frappe", layers.enabled_jobs(self.repo))
        (self.repo / "app").mkdir()
        (self.repo / "app" / "hooks.py").write_text("")
        self.assertIn("semgrep-frappe", layers.enabled_jobs(self.repo))
        self.assertIn("gitleaks", layers.enabled_jobs(self.repo))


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
        # A copy of ai-coding, so the tests do not depend on the checkout that runs them.
        self.ai = base.resolve() / "ai-coding"
        for folder in ("scripts", "standards", "skills"):
            shutil.copytree(ROOT / folder, self.ai / folder, ignore=shutil.ignore_patterns("__pycache__"))
        git(self.ai, "init", "-q")
        git(self.ai, "add", "-A")
        git(self.ai, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "init")

    def tearDown(self):
        self.tmp.cleanup()

    def run_sync(self, *args, script=None):
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        env.pop("FRAPPE_MAJOR", None)
        script = script or self.ai / "scripts" / "sync-skills.py"
        return subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, env=env)

    def test_repo_gets_type_skills_and_exclude_entries(self):
        self.assertEqual(self.run_sync(str(self.repo)).returncode, 0)
        link = self.repo / ".claude" / "skills" / "frappe-app-dev"
        self.assertTrue(link.is_symlink())
        self.assertTrue((self.repo / ".agents" / "skills" / "frappe-code-review").is_symlink())
        self.assertFalse((self.repo / ".claude" / "skills" / "code-style").exists())
        exclude = (self.repo / ".git" / "info" / "exclude").read_text()
        self.assertIn("/.claude/skills/frappe-app-dev", exclude)
        status = subprocess.run(
            ["git", "status", "--porcelain"], cwd=self.repo, capture_output=True, text=True
        ).stdout
        self.assertNotIn(".claude", status)

    def test_check_reports_then_passes(self):
        self.assertEqual(self.run_sync(str(self.repo), "--check").returncode, 1)
        self.run_sync(str(self.repo))
        self.assertEqual(self.run_sync(str(self.repo), "--check").returncode, 0)

    def add_app_worktree(self):
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "init")
        worktree = self.repo.parent / "app_worktree"
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        subprocess.run(
            ["git", "worktree", "add", "-q", str(worktree), "-b", "w"],
            cwd=self.repo,
            check=True,
            capture_output=True,
            env=env,
        )
        return worktree

    def test_new_worktree_has_the_skill_links(self):
        self.run_sync(str(self.repo))
        worktree = self.add_app_worktree()
        self.assertTrue((worktree / ".claude" / "skills" / "frappe-app-dev").is_symlink())
        self.assertEqual(self.run_sync(str(worktree), "--check").returncode, 0)

    def test_post_checkout_hook_of_the_repo_stays(self):
        hook = self.repo / ".git" / "hooks" / "post-checkout"
        hook.write_text("#!/bin/sh\necho mine\n")
        result = self.run_sync(str(self.repo))
        self.assertEqual(hook.read_text(), "#!/bin/sh\necho mine\n")
        self.assertIn("post-checkout", result.stdout)

    def test_check_and_hooks_path_write_no_hook(self):
        hook = self.repo / ".git" / "hooks" / "post-checkout"
        self.run_sync(str(self.repo), "--check")
        self.assertFalse(hook.exists())
        git(self.repo, "config", "core.hooksPath", str(self.repo.parent / "shared-hooks"))
        self.run_sync(str(self.repo))
        self.assertFalse((self.repo.parent / "shared-hooks").exists())

    def test_global_removes_type_links_and_keeps_real_dirs(self):
        target = self.home / ".claude" / "skills"
        target.mkdir(parents=True)
        (target / "frappe-app-dev").symlink_to(self.store / "frappe-app-dev")
        (target / "my-own-skill").mkdir()
        self.run_sync("--global")
        self.assertFalse((target / "frappe-app-dev").exists())
        self.assertTrue((target / "code-style").is_symlink())
        self.assertTrue((target / "my-own-skill").is_dir())

    def test_repo_gets_a_skill_from_the_skills_folder_of_ai_coding(self):
        self.run_sync(str(self.repo))
        for target in (".claude", ".agents"):
            link = self.repo / target / "skills" / "frappe-app-rules"
            self.assertEqual(link.resolve(), self.ai / "skills" / "frappe-app-rules")
        self.assertIn(
            "/.claude/skills/frappe-app-rules", (self.repo / ".git" / "info" / "exclude").read_text()
        )
        self.assertEqual(self.run_sync(str(self.repo), "--check").returncode, 0)

    def test_link_into_the_skills_folder_of_ai_coding_is_removed_outside_its_layer(self):
        target = self.home / ".claude" / "skills"
        target.mkdir(parents=True)
        (target / "frappe-app-rules").symlink_to(self.ai / "skills" / "frappe-app-rules")
        self.run_sync("--global")
        self.assertFalse((target / "frappe-app-rules").is_symlink())

    def add_worktree(self):
        worktree = self.ai / ".claude" / "worktrees" / "w"
        git(self.ai, "worktree", "add", "-q", str(worktree), "-b", "w")
        return worktree

    def test_run_from_a_worktree_links_into_the_main_checkout(self):
        worktree = self.add_worktree()
        self.run_sync(str(self.repo), script=worktree / "scripts" / "sync-skills.py")
        link = self.repo / ".claude" / "skills" / "frappe-app-rules"
        self.assertEqual(plain(os.readlink(link)), str(self.ai / "skills" / "frappe-app-rules"))

    def test_own_skill_link_into_a_worktree_is_replaced(self):
        worktree = self.add_worktree()
        outside = self.ai.parent / "outside"
        git(self.ai, "worktree", "add", "-q", str(outside), "-b", "o")
        link = self.repo / ".claude" / "skills" / "frappe-app-rules"
        link.parent.mkdir(parents=True)
        # live worktree, removed worktree inside the checkout, removed worktree elsewhere
        for old in (worktree, outside, self.ai / ".claude" / "worktrees" / "gone", self.ai.parent / "gone"):
            if link.is_symlink():
                link.unlink()
            link.symlink_to(old / "skills" / "frappe-app-rules")
            self.assertEqual(self.run_sync(str(self.repo), "--check").returncode, 1, old)
            result = self.run_sync(str(self.repo))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(plain(os.readlink(link)), str(self.ai / "skills" / "frappe-app-rules"), old)

    def test_dangling_own_skill_link_outside_its_layer_is_removed(self):
        target = self.home / ".claude" / "skills"
        target.mkdir(parents=True)
        (target / "frappe-app-rules").symlink_to(self.ai.parent / "gone" / "skills" / "frappe-app-rules")
        self.run_sync("--global")
        self.assertFalse((target / "frappe-app-rules").is_symlink())

    def test_missing_skill_is_reported(self):
        result = self.run_sync(str(self.repo))
        self.assertIn("fix-issue is not in", result.stdout)

    def settings(self):
        return json.loads((self.repo / ".claude" / "settings.local.json").read_text())

    def test_overrides_switch_off_skills_and_plugins_outside_the_layers(self):
        self.run_sync(str(self.repo))
        settings = self.settings()
        self.assertEqual(
            settings["skillOverrides"],
            {"ha-suggest": "off", "home-assistant-best-practices": "off"},
        )
        self.assertIs(settings["enabledPlugins"]["frontend-design@claude-plugins-official"], False)
        self.assertNotIn("caveman@caveman", settings["enabledPlugins"])
        self.assertIn("/.claude/settings.local.json", (self.repo / ".git" / "info" / "exclude").read_text())

    def test_plain_repo_switches_off_the_type_skills(self):
        plain = self.repo.parent / "plain"
        plain.mkdir()
        git(plain, "init", "-q")
        self.run_sync(str(plain))
        off = json.loads((plain / ".claude" / "settings.local.json").read_text())["skillOverrides"]
        self.assertEqual(off.get("frappe-app-dev"), "off")
        self.assertNotIn("code-style", off)

    def test_folder_without_git_is_synced_and_gets_no_exclude(self):
        folder = self.repo.parent / "no_git"
        folder.mkdir()
        result = self.run_sync(str(folder), "--hook")
        self.assertEqual(result.returncode, 0, result.stderr)
        for target in (".claude", ".agents"):
            self.assertTrue((folder / target / "skills").is_dir())
        self.assertTrue((folder / ".claude" / "settings.local.json").is_file())
        self.assertFalse((folder / ".git").exists())

    def test_home_assistant_repo_loads_no_frappe_skills(self):
        ha = self.repo.parent / "ha"
        ha.mkdir()
        git(ha, "init", "-q")
        (ha / "configuration.yaml").write_text("")
        result = self.run_sync(str(ha))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("layers home-assistant", result.stdout)
        for target in (".claude", ".agents"):
            self.assertFalse((ha / target / "skills" / "frappe-app-dev").exists())
            self.assertFalse((ha / target / "skills" / "frappe-app-rules").exists())
        off = json.loads((ha / ".claude" / "settings.local.json").read_text())["skillOverrides"]
        self.assertEqual(off.get("frappe-app-dev"), "off")
        self.assertEqual(self.run_sync(str(ha), "--check").returncode, 0)

    def test_overrides_keep_other_keys_and_entries(self):
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude" / "settings.local.json").write_text(
            json.dumps(
                {
                    "permissions": {"allow": ["Bash(ls)"]},
                    "skillOverrides": {"mine": "off", "frappe-app-dev": "off"},
                    "enabledPlugins": {"mine@x": True},
                }
            )
        )
        self.run_sync(str(self.repo))
        settings = self.settings()
        self.assertEqual(settings["permissions"], {"allow": ["Bash(ls)"]})
        self.assertEqual(settings["skillOverrides"]["mine"], "off")
        self.assertNotIn("frappe-app-dev", settings["skillOverrides"])
        self.assertIs(settings["enabledPlugins"]["mine@x"], True)

    def test_check_fails_when_an_override_is_missing_and_changes_nothing(self):
        self.run_sync(str(self.repo))
        (self.repo / ".claude" / "settings.local.json").write_text("{}")
        result = self.run_sync(str(self.repo), "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("switch off plugin frontend-design@claude-plugins-official", result.stdout)
        self.assertEqual(self.settings(), {})

    def test_output_reports_the_tokens_saved_for_an_enabled_plugin(self):
        plugin = self.home / "plugins" / "fd"
        (plugin / "skills" / "s").mkdir(parents=True)
        (plugin / "skills" / "s" / "SKILL.md").write_text(
            "---\nname: s\ndescription: " + "x" * 400 + "\n---\n"
        )
        (self.home / ".claude" / "plugins").mkdir(parents=True)
        (self.home / ".claude" / "plugins" / "installed_plugins.json").write_text(
            json.dumps(
                {"plugins": {"frontend-design@claude-plugins-official": [{"installPath": str(plugin)}]}}
            )
        )
        (self.home / ".claude" / "settings.json").write_text(
            json.dumps({"enabledPlugins": {"frontend-design@claude-plugins-official": True}})
        )
        result = self.run_sync(str(self.repo))
        self.assertIn("saves about 101 tokens", result.stdout)

    def test_hook_prints_one_short_line_and_nothing_when_unchanged(self):
        first = self.run_sync(str(self.repo), "--hook")
        self.assertEqual(first.returncode, 0)
        self.assertEqual(len(first.stdout.strip().splitlines()), 1)
        self.assertIn("tokens per message", first.stdout)
        self.assertEqual(self.run_sync(str(self.repo), "--hook").stdout, "")


class LinkTest(unittest.TestCase):
    """How the script reads a link, also on Windows."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.store = self.base / "store"
        (self.store / "code-style").mkdir(parents=True)
        self.target = self.base / "target"
        self.target.mkdir()
        self.script = load_script()

    def tearDown(self):
        self.tmp.cleanup()

    def test_windows_prefix_is_stripped(self):
        link = self.target / "code-style"
        link.symlink_to(self.store / "code-style")
        with mock.patch("os.readlink", return_value="\\\\?\\" + str(self.store / "code-style")):
            self.assertEqual(self.script.link_destination(link), self.store / "code-style")
            self.assertEqual(list(self.script.store_links(self.target, [self.store])), ["code-style"])

    @unittest.skipUnless(os.name == "nt", "a UNC path is absolute on Windows only")
    def test_windows_unc_prefix_is_stripped(self):
        link = self.target / "code-style"
        link.symlink_to(self.store / "code-style")
        with mock.patch("os.readlink", return_value="\\\\?\\UNC\\host\\share\\skills"):
            self.assertTrue(str(self.script.link_destination(link)).startswith("\\\\host\\share"))

    @unittest.skipUnless(os.name == "nt", "junctions exist on Windows only")
    def test_junction_counts_as_a_link(self):
        junction = self.target / "code-style"
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(junction), str(self.store / "code-style")],
            check=True,
            capture_output=True,
        )
        self.assertEqual(list(self.script.store_links(self.target, [self.store])), ["code-style"])

    def test_install_runs_npx_for_each_missing_skill_with_a_source(self):
        config = {"sources": {"ui-design": "frappe/skills"}}
        ran = []
        with mock.patch.object(self.script.shutil, "which", return_value="npx"), mock.patch.object(
            self.script.subprocess, "run", side_effect=lambda cmd: ran.append(cmd) or mock.Mock(returncode=0)
        ):
            failed = self.script.install_missing(config, self.store, ["code-style", "ui-design", "other"])
        self.assertEqual(
            ran, [["npx", "--yes", "skills", "add", "frappe/skills", "--skill", "ui-design", "-g", "-y"]]
        )
        self.assertEqual(failed, ["other"])


if __name__ == "__main__":
    unittest.main()
