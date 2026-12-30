import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "sync-settings.py"
spec = importlib.util.spec_from_file_location("sync_settings", SCRIPT)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)

GUARD = {
    "matcher": "Bash|Edit",
    "hooks": [{"type": "command", "command": 'python3 "$HOME/ai-coding/scripts/guard.py"'}],
}
RTK = {"matcher": "Bash", "hooks": [{"type": "command", "command": "rtk hook claude"}]}


class MergeTest(unittest.TestCase):
    def test_keeps_personal_keys(self):
        out = sync.merge({"theme": "dark", "model": "sonnet"}, {"worktree": {"baseRef": "head"}})
        self.assertEqual(out, {"theme": "dark", "model": "sonnet", "worktree": {"baseRef": "head"}})

    def test_list_keeps_own_items(self):
        out = sync.merge({"permissions": {"deny": ["Bash(a)"]}}, {"permissions": {"deny": ["Bash(b)"]}})
        self.assertEqual(out["permissions"]["deny"], ["Bash(a)", "Bash(b)"])

    def test_hook_with_old_absolute_path_is_replaced_and_ordered_first(self):
        home = os.path.expanduser("~")
        old = {
            "matcher": "Bash",
            "hooks": [{"type": "command", "command": f"python3 {home}/ai-coding/scripts/guard.py"}],
        }
        mine = {"matcher": "Read", "hooks": [{"type": "command", "command": "my-hook"}]}
        out = sync.merge({"hooks": {"PreToolUse": [mine, RTK, old]}}, {"hooks": {"PreToolUse": [GUARD, RTK]}})
        self.assertEqual(out["hooks"]["PreToolUse"], [GUARD, RTK, mine])

    def test_merge_is_idempotent(self):
        once = sync.merge({"hooks": {"PreToolUse": [RTK]}}, {"hooks": {"PreToolUse": [GUARD, RTK]}})
        self.assertEqual(sync.merge(once, {"hooks": {"PreToolUse": [GUARD, RTK]}}), once)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = dict(os.environ, CLAUDE_CONFIG_DIR=self.tmp.name)
        self.settings = Path(self.tmp.name) / "settings.json"
        self.settings.write_text(json.dumps({"theme": "dark"}))

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=self.env
        )

    def test_check_then_write_then_up_to_date(self):
        self.assertEqual(self.run_script("--global", "--check").returncode, 1)
        self.assertEqual(json.loads(self.settings.read_text()), {"theme": "dark"})
        self.assertEqual(self.run_script("--global").returncode, 0)
        data = json.loads(self.settings.read_text())
        self.assertEqual(data["theme"], "dark")
        self.assertIn("guard.py", data["hooks"]["PreToolUse"][0]["hooks"][0]["command"])
        self.assertTrue(Path(str(self.settings) + ".bak").exists())
        self.assertEqual(self.run_script("--global", "--check").returncode, 0)

    def test_global_layer_denies_bash_reads_before_rtk_and_enables_caveman(self):
        self.run_script("--global")
        data = json.loads(self.settings.read_text())
        commands = [h["hooks"][0]["command"] for h in data["hooks"]["PreToolUse"]]
        deny = next(i for i, c in enumerate(commands) if "deny-bash-reads.py" in c)
        self.assertLess(deny, commands.index("rtk hook claude"))
        self.assertTrue(data["enabledPlugins"]["caveman@caveman"])
        self.settings.write_text(json.dumps({**data, "enabledPlugins": {"caveman@caveman": False}}))
        self.assertEqual(self.run_script("--global", "--check").returncode, 1)

    def test_every_layer_enables_caveman(self):
        # A repo file overrides the user file, so each layer must set it (#105).
        data = json.loads((ROOT / "standards" / "claude-settings.json").read_text())
        for name, layer in data["layers"].items():
            self.assertIs(layer.get("enabledPlugins", {}).get("caveman@caveman"), True, name)

    def test_repo_without_type_settings_is_left_alone(self):
        repo = Path(self.tmp.name) / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        self.assertEqual(self.run_script(str(repo)).returncode, 0)
        self.assertFalse((repo / ".claude" / "settings.json").exists())


class GlobalLayerTest(unittest.TestCase):
    def test_session_start_prunes_skills_by_layer(self):
        layer = json.loads((ROOT / "standards" / "claude-settings.json").read_text())["layers"]["global"]
        commands = [h["command"] for entry in layer["hooks"]["SessionStart"] for h in entry["hooks"]]
        self.assertIn(
            'python3 "$HOME/ai-coding/scripts/sync-skills.py" "$CLAUDE_PROJECT_DIR" --hook || true', commands
        )
        self.assertIn('python3 "$HOME/ai-coding/scripts/session-check.py" --hook', commands)

    def test_stop_hook_makes_the_agent_leave_a_pushed_worktree(self):
        layer = json.loads((ROOT / "standards" / "claude-settings.json").read_text())["layers"]["global"]
        commands = [h["command"] for entry in layer["hooks"]["Stop"] for h in entry["hooks"]]
        self.assertIn('python3 "$HOME/ai-coding/scripts/worktree-exit-check.py"', commands)

    def test_session_start_runs_the_repo_sync_once(self):
        layer = json.loads((ROOT / "standards" / "claude-settings.json").read_text())["layers"]["global"]
        commands = [h["command"] for entry in layer["hooks"]["SessionStart"] for h in entry["hooks"]]
        self.assertEqual(commands.count('python3 "$HOME/ai-coding/scripts/sync-repos.py" --hook'), 1)
        self.assertGreaterEqual(layer["hooks"]["SessionStart"][0]["hooks"][0]["timeout"], 60)


class FrappeAppLayerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        (self.repo / "app").mkdir()
        (self.repo / "app" / "hooks.py").write_text("")
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude" / "settings.json").write_text(json.dumps({"enabledPlugins": {"x@y": True}}))

    def tearDown(self):
        self.tmp.cleanup()

    def test_writes_permissions_and_keeps_plugins(self):
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        data = json.loads((self.repo / ".claude" / "settings.json").read_text())
        self.assertEqual(data["enabledPlugins"], {"x@y": True, "caveman@caveman": True})
        self.assertIn("Bash(git commit *)", data["permissions"]["allow"])
        self.assertIn("Bash(bench * migrate*)", data["permissions"]["deny"])

    def test_writes_the_env_prompt_hook_once(self):
        for _ in range(2):
            subprocess.run(
                [sys.executable, str(SCRIPT), str(self.repo)], capture_output=True, text=True, check=True
            )
        data = json.loads((self.repo / ".claude" / "settings.json").read_text())
        commands = [h["command"] for entry in data["hooks"]["UserPromptSubmit"] for h in entry["hooks"]]
        self.assertEqual(commands, ['python3 "$HOME/ai-coding/scripts/env-prompt.py"'])


class GlobalVerboseAndShellTest(unittest.TestCase):
    def test_global_layer_checks_the_worktree_at_each_prompt(self):
        entries = sync.layer_settings(["global"])["hooks"]["UserPromptSubmit"]
        commands = [h["command"] for entry in entries for h in entry["hooks"]]
        self.assertIn('python3 "$HOME/ai-coding/scripts/session-check.py" --prompt', commands)

    def test_global_layer_turns_verbose_off(self):
        self.assertIs(sync.layer_settings(["global"])["verbose"], False)

    def test_guard_and_rtk_also_run_for_the_powershell_tool(self):
        pre = sync.layer_settings(["global"])["hooks"]["PreToolUse"]
        for name in ("guard.py", "rtk hook claude"):
            entry = next(e for e in pre if name in e["hooks"][0]["command"])
            self.assertIn("PowerShell", entry["matcher"].split("|"))


class GlobalModelTest(unittest.TestCase):
    def test_global_layer_sets_opusplan(self):
        self.assertEqual(sync.layer_settings(["global"])["model"], "opusplan")


class StatuslineTest(unittest.TestCase):
    def run_line(self, data, threshold=None):
        env = dict(os.environ, NO_COLOR="1")
        env.pop("CLAUDE_AUTOCOMPACT_PCT_OVERRIDE", None)
        if threshold:
            env["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"] = threshold
        out = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "statusline.py")],
            input=json.dumps(data),
            capture_output=True,
            text=True,
            env=env,
        )
        return out.stdout.strip()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x"],
            cwd=self.repo,
            check=True,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def at(self, used, threshold="60"):
        return self.run_line(
            {"workspace": {"current_dir": str(self.repo)}, "context_window": {"used_percentage": used}},
            threshold,
        )

    def test_no_advice_below_the_warn_level(self):
        self.assertTrue(self.at(44).endswith("ctx 44%"))

    def test_unpushed_commit_means_compact(self):
        self.assertTrue(self.at(50).endswith("-> /compact (work open)"))

    def test_uncommitted_change_means_compact(self):
        (self.repo / "f").write_text("x")
        self.assertTrue(self.at(61).endswith("-> /compact (work open)"))

    def test_pushed_and_clean_means_clear(self):
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True
        ).stdout.strip()
        subprocess.run(["git", "update-ref", "refs/remotes/origin/master", head], cwd=self.repo, check=True)
        self.assertTrue(self.at(61).endswith("-> /clear (work saved)"))

    def test_global_layer_sets_the_auto_compact_threshold(self):
        config = json.loads((ROOT / "standards" / "claude-settings.json").read_text())
        value = config["layers"]["global"]["env"]["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"]
        self.assertTrue(30 <= int(value) <= 83, "the override can only lower the default (about 83%)")

    def test_shows_model_effort_and_context(self):
        line = self.run_line(
            {
                "workspace": {"current_dir": "/x/repo"},
                "model": {"display_name": "Opus 5.5"},
                "effort": {"level": "high"},
                "context_window": {
                    "used_percentage": 42.4,
                    "total_input_tokens": 84800,
                    "context_window_size": 200000,
                },
            }
        )
        self.assertEqual(line, "repo | Opus 5.5 | effort:high | ctx 42% 85k/200k")

    def test_default_threshold_is_80_outside_git(self):
        line = self.run_line(
            {"workspace": {"current_dir": self.tmp.name + "/none"}, "context_window": {"used_percentage": 85}}
        )
        self.assertTrue(line.endswith("ctx 85% -> /compact (work open)"))

    def test_bad_input_still_prints_a_line(self):
        env = dict(os.environ, NO_COLOR="1")
        out = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "statusline.py")],
            input="nope",
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertIn("ctx n/a", out.stdout)


if __name__ == "__main__":
    unittest.main()
