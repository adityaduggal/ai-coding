"""The guard asks before an expensive model writes files or starts a dearer agent (#217)."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / "scripts" / "guard.py"
LINE = ROOT / "scripts" / "agent-line.py"
OPUS, SONNET = "claude-opus-5-6", "claude-sonnet-5-6"
LONG = "x\n" * 30


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.repo = self.home / "repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.branch("feat/7-x")
        agents = self.home / ".claude" / "agents"
        agents.mkdir(parents=True)
        for name, model in (("builder", SONNET), ("reviewer", OPUS), ("chores", "claude-haiku-5-5")):
            (agents / (name + ".md")).write_text(
                "---\nname: %s\nmodel: %s\neffort: low\n---\n" % (name, model)
            )
        self.env = dict(os.environ, HOME=str(self.home), TMPDIR=self.tmp.name)

    def branch(self, name):
        subprocess.run(
            ["git", "-C", str(self.repo), "symbolic-ref", "HEAD", "refs/heads/" + name], check=True
        )

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, script, **data):
        data.setdefault("cwd", str(self.repo))
        data.setdefault("session_id", "s1")
        data.setdefault("hook_event_name", "PreToolUse")
        done = subprocess.run(
            [sys.executable, str(script)],
            input=json.dumps(data),
            capture_output=True,
            text=True,
            env=self.env,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("error", done.stderr)
        return json.loads(done.stdout) if done.stdout else {}

    def decision(self, tool, tool_input, model=OPUS, **data):
        out = self.run_hook(GUARD, tool_name=tool, tool_input=tool_input, model=model, **data)
        specific = out.get("hookSpecificOutput", {})
        if "[model-cost]" not in specific.get("permissionDecisionReason", ""):
            return "allow"
        return specific["permissionDecision"]

    def write(self, content=LONG, name="a.py", **data):
        return self.decision("Write", {"file_path": str(self.repo / name), "content": content}, **data)


class WriteTest(Case):
    def test_a_long_write_on_opus_asks(self):
        self.assertEqual(self.write(), "ask")

    def test_sonnet_writes_without_a_question(self):
        self.assertEqual(self.write(model=SONNET), "allow")

    def test_plan_and_review_need_no_question(self):
        self.assertEqual(self.write(agent_type="thinker", agent_id="a"), "allow")
        self.assertEqual(self.write(permission_mode="plan"), "allow")

    def test_a_file_outside_a_repo_is_free(self):
        self.assertEqual(
            self.decision("Write", {"file_path": str(self.home / "n.md"), "content": LONG}), "allow"
        )

    def test_small_edits_are_free_until_they_add_up_to_20_lines(self):
        self.assertEqual(self.write("x\n" * 15, "a.py"), "allow")
        self.assertEqual(self.write("x\n" * 15, "b.py"), "ask")

    def test_a_small_edit_in_a_subagent_asks(self):
        self.assertEqual(self.write("x\n", agent_type="general-purpose", agent_id="a"), "ask")

    def test_an_edit_counts_only_the_changed_lines(self):
        (self.repo / "a.py").write_text(LONG)
        edit = {"file_path": str(self.repo / "a.py"), "old_string": LONG + "a\n", "new_string": LONG + "b\n"}
        self.assertEqual(self.decision("Edit", edit), "allow")

    def test_bash_writes_count(self):
        for command in (
            "cat > a.py <<'EOF'\n%sEOF" % LONG,
            "python3 - <<'EOF'\n%sopen('a.py', 'w').write('x')\nEOF" % LONG,
        ):
            self.assertEqual(self.decision("Bash", {"command": command}), "ask", command)

    def test_a_python_script_outside_the_repo_counts(self):
        script = self.home / "w.py"
        script.write_text("# x\n" * 30 + "open('a.py', 'w').write('x')\n")
        self.assertEqual(self.decision("Bash", {"command": "python3 %s" % script}), "ask")

    def test_reading_commands_are_free(self):
        for command in ("git status", "python3 -m unittest", "grep -n x a.py > %s" % (self.home / "o")):
            self.assertEqual(self.decision("Bash", {"command": command}), "allow", command)

    def test_a_yes_lasts_for_the_session_and_the_issue(self):
        call = {"file_path": str(self.repo / "a.py"), "content": LONG}
        self.assertEqual(self.write(tool_use_id="t1"), "ask")
        self.run_hook(
            GUARD, hook_event_name="PostToolUse", tool_name="Write", tool_input=call, tool_use_id="t1"
        )
        self.assertEqual(self.write(), "allow")
        self.assertEqual(self.write(session_id="s2"), "ask")
        self.branch("feat/8-y")
        self.assertEqual(self.write(), "ask")

    def test_without_a_yes_it_asks_again(self):
        self.assertEqual(self.write(tool_use_id="t1"), "ask")
        self.assertEqual(self.write(tool_use_id="t2"), "ask")


class AgentTest(Case):
    def agent(self, kind, model=None, caller=SONNET):
        tool_input = {"subagent_type": kind, "prompt": "p"}
        if model:
            tool_input["model"] = model
        return self.decision("Agent", tool_input, model=caller)

    def test_the_defined_model_is_free(self):
        self.assertEqual(self.agent("builder"), "allow")
        self.assertEqual(self.agent("reviewer"), "allow")
        self.assertEqual(self.agent("reviewer", "sonnet"), "allow")
        self.assertEqual(self.agent("Plan", "opus"), "allow")

    def test_a_dearer_model_asks(self):
        self.assertEqual(self.agent("builder", "opus"), "ask")
        self.assertEqual(self.agent("chores", "sonnet"), "ask")
        self.assertEqual(self.agent("reviewer", "fable"), "ask")

    def test_an_agent_that_inherits_opus_asks(self):
        self.assertEqual(self.agent("general-purpose", caller=OPUS), "ask")
        self.assertEqual(self.agent("general-purpose"), "allow")


class ApprovedTest(Case):
    def gate(self, body):
        sys.path.insert(0, str(ROOT / "scripts" / "lib"))
        import costgate

        return costgate.verdict(body)

    def test_an_approved_issue_denies_unless_the_text_allows_opus(self):
        self.assertEqual(self.gate("text"), "deny")
        self.assertEqual(self.gate("text\nModels: opus\n"), "allow")
        self.assertEqual(self.gate(None), "ask")


class ReviewTest(Case):
    """Defects that the review of #217 found."""

    def test_a_large_rewrite_is_quick(self):
        (self.repo / "a.json").write_text('{"a": 1},\n' * 6000)
        started = time.time()
        self.assertEqual(self.write('{"a": 2},\n' * 6000, "a.json"), "ask")
        self.assertLess(time.time() - started, 5)

    def test_the_state_of_one_repo_does_not_reach_another(self):
        call = {"file_path": str(self.repo / "a.py"), "content": LONG}
        self.write(tool_use_id="t1")
        self.run_hook(
            GUARD, hook_event_name="PostToolUse", tool_name="Write", tool_input=call, tool_use_id="t1"
        )
        other = self.home / "other"
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        subprocess.run(["git", "-C", str(other), "symbolic-ref", "HEAD", "refs/heads/feat/7-x"], check=True)
        call = {"file_path": str(other / "a.py"), "content": LONG}
        self.assertEqual(self.decision("Write", call, cwd=str(other)), "ask")

    def test_python_that_writes_outside_the_repo_is_free(self):
        for code in ("open('%s', 'w').write('x')", "from pathlib import Path\nPath('%s').write_text('x')"):
            command = 'python3 -c "%s"' % (code % (self.home / "o"))
            self.assertEqual(
                self.decision("Bash", {"command": command}, agent_type="x", agent_id="a"), "allow"
            )

    def test_a_cheap_plugin_agent_is_free(self):
        folder = self.home / ".claude" / "plugins" / "cache" / "m" / "cave" / "1" / "agents"
        folder.mkdir(parents=True)
        (folder / "finder.md").write_text("---\nname: finder\nmodel: haiku\n---\n")
        self.assertEqual(self.decision("Agent", {"subagent_type": "cave:finder"}), "allow")

    def test_plan_mode_and_review_start_agents_without_a_question(self):
        call = {"subagent_type": "general-purpose"}
        self.assertEqual(self.decision("Agent", call, permission_mode="plan"), "allow")
        self.assertEqual(self.decision("Agent", call, agent_type="thinker", agent_id="a"), "allow")

    def test_the_question_shows_next_to_another_question(self):
        command = "gh pr create --draft && cat > a.py <<'EOF'\n%sEOF" % LONG
        out = self.run_hook(GUARD, tool_name="Bash", tool_input={"command": command}, model=OPUS)
        reason = out["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("gh-pr-create", reason)
        self.assertIn("[model-cost]", reason)

    def test_an_answer_of_github_gets_old(self):
        sys.path.insert(0, str(ROOT / "scripts" / "lib"))
        import costgate

        bodies = ["text", "text\nModels: opus"]
        state = costgate.State("review-%s" % self.home.name)
        with mock.patch.object(costgate, "approved_body", lambda number: bodies.pop(0)):
            self.assertEqual(costgate.answer(state, "k", 7, now=0), "deny")
            self.assertEqual(costgate.answer(state, "k", 7, now=60), "deny")
            self.assertEqual(costgate.answer(state, "k", 7, now=costgate.FRESH_SECONDS + 1), "allow")

    def test_no_answer_of_github_is_not_kept(self):
        sys.path.insert(0, str(ROOT / "scripts" / "lib"))
        import costgate

        state = costgate.State("review-%s" % self.home.name)
        with mock.patch.object(costgate, "approved_body", side_effect=OSError):
            self.assertEqual(costgate.answer(state, "k", 7, now=0), "ask")
        self.assertEqual(state.part("verdict"), {})


class LineTest(Case):
    def test_start_line(self):
        out = self.run_hook(LINE, tool_name="Agent", tool_input={"subagent_type": "builder"}, model=OPUS)
        self.assertEqual(out["systemMessage"], "builder: sonnet-5-6, effort low")

    def test_end_line_waits_for_a_hook_that_can_show_it(self):
        transcript = self.home / "agent.jsonl"
        row = {
            "type": "assistant",
            "message": {"id": "m1", "usage": {"input_tokens": 1000, "output_tokens": 50}},
        }
        transcript.write_text((json.dumps(row) + "\n") * 2)
        out = self.run_hook(
            LINE,
            hook_event_name="SubagentStop",
            agent_type="builder",
            agent_id="a1",
            model=SONNET,
            effort={"level": "medium"},
            agent_transcript_path=str(transcript),
        )
        self.assertEqual(out, {})
        out = self.run_hook(LINE, hook_event_name="Stop")
        self.assertEqual(out["systemMessage"], "builder: sonnet-5-6, effort medium, 1.0k in, 50 out")
        self.assertEqual(self.run_hook(LINE, hook_event_name="Stop"), {})

    def test_internal_agents_are_silent(self):
        self.run_hook(LINE, hook_event_name="SubagentStop", agent_type="", model=SONNET)
        self.assertEqual(self.run_hook(LINE, hook_event_name="Stop"), {})


if __name__ == "__main__":
    unittest.main()
