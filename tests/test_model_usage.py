import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "model-usage.py"
DAY = "2026-12-20T10:00:00.000Z"


def call(name, call_id, model="claude-opus-5-6", day=DAY, **tool_input):
    block = {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}
    return {"type": "assistant", "timestamp": day, "message": {"model": model, "content": [block]}}


def result(call_id, failed=False, **tool_use_result):
    block = {"type": "tool_result", "tool_use_id": call_id, "is_error": failed}
    return {
        "type": "user",
        "timestamp": DAY,
        "message": {"content": [block]},
        "toolUseResult": tool_use_result or "text",
    }


def answer(message_id, model="claude-opus-5-6", day=DAY, agent=None, output=0):
    usage = {"input_tokens": 10, "cache_creation_input_tokens": 20}
    usage.update(cache_read_input_tokens=30, output_tokens=output)
    message = {"id": message_id, "model": model, "usage": usage, "content": []}
    return {"type": "assistant", "timestamp": day, "attributionAgent": agent, "message": message}


class ModelUsageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, *rows):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("".join(json.dumps(row) + "\n" for row in rows))

    def run_script(self, *args):
        command = [sys.executable, str(SCRIPT), *(args or [str(self.root)]), "--until", "2026-12-30"]
        done = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def report(self, *args):
        return json.loads(self.run_script(*(args or [str(self.root)]), "--json"))

    def test_adds_tokens_for_each_agent_and_model(self):
        self.write("p/s.jsonl", answer("m1", output=1), answer("m1", output=5), answer("m2", output=2))
        self.write("p/resumed.jsonl", answer("m1", output=5))
        self.write("p/s/subagents/agent-a.jsonl", answer("m3", "claude-haiku-5-5", agent="digest", output=3))
        self.write("p/old.jsonl", answer("m4", day="2026-11-01T10:00:00.000Z", output=9))
        main = {"agent": "main", "model": "claude-opus-5-6", "input": 20, "cache_write": 40}
        digest = {"agent": "digest", "model": "claude-haiku-5-5", "input": 10, "cache_write": 20}
        self.assertEqual(
            self.report()["tokens"],
            [{**main, "cache_read": 60, "output": 7}, {**digest, "cache_read": 30, "output": 3}],
        )

    def test_a_row_with_no_usage_is_skipped(self):
        row = answer("m1")
        row["message"]["usage"] = None
        self.write("p/s.jsonl", row)
        self.assertEqual(self.report()["tokens"], [])

    def test_counts_web_calls_for_each_model_and_place(self):
        self.write("p/s.jsonl", call("WebSearch", "1"), call("WebSearch", "2"), call("Read", "3"))
        self.write("p/s/subagents/agent-a.jsonl", call("WebFetch", "4", "claude-haiku-5-5"))
        self.assertEqual(
            self.report()["calls"],
            [
                {
                    "tool": "WebFetch",
                    "model": "claude-haiku-5-5",
                    "place": "subagent",
                    "calls": 1,
                    "failed": 0,
                },
                {"tool": "WebSearch", "model": "claude-opus-5-6", "place": "main", "calls": 2, "failed": 0},
            ],
        )

    def test_a_copied_row_counts_once(self):
        self.write("p/s.jsonl", call("WebSearch", "1"), call("WebSearch", "1"))
        self.write("p/resumed.jsonl", call("WebSearch", "1"))
        self.assertEqual(self.report()["calls"][0]["calls"], 1)

    def test_a_failed_or_denied_call_is_counted_apart(self):
        self.write(
            "p/s.jsonl", call("WebSearch", "1"), result("1", failed=True), call("WebSearch", "2"), result("2")
        )
        row = self.report()["calls"][0]
        self.assertEqual((row["calls"], row["failed"]), (1, 1))

    def test_rows_outside_the_window_do_not_count(self):
        self.write(
            "p/s.jsonl",
            call("WebSearch", "1", day="2026-12-16T23:59:59Z"),
            call("WebSearch", "2", day="2026-12-17T00:00:00Z"),
            call("WebSearch", "3", day="2026-12-30T23:59:59Z"),
            call("WebSearch", "4", day="2026-12-31T00:00:00Z"),
        )
        report = self.report()
        self.assertEqual(report["calls"][0]["calls"], 2)
        self.assertEqual((report["since"], report["until"]), ("2026-12-17", "2026-12-30"))

    def test_agent_calls_show_the_agent_and_the_model_it_ran_on(self):
        self.write(
            "p/s.jsonl",
            call("Agent", "1", subagent_type="ai-small"),
            result("1", agentId="a", resolvedModel="claude-haiku-5-5"),
            call("Agent", "2"),
        )
        report = self.report()
        self.assertEqual(report["calls"][0]["tool"], "Agent")
        self.assertEqual(
            report["agents"],
            [
                {"agent": "ai-small", "model": "claude-haiku-5-5", "calls": 1},
                {"agent": "general-purpose", "model": "unknown", "calls": 1},
            ],
        )

    def test_agent_runs_show_effort_first_and_largest_prompt(self):
        def turn(cached, new, day=DAY):
            usage = {"input_tokens": 2, "cache_read_input_tokens": cached, "cache_creation_input_tokens": new}
            row = {"type": "assistant", "timestamp": day, "attributionAgent": "digest", "effort": "low"}
            return dict(row, message={"model": "claude-haiku-5-5", "usage": usage, "content": []})

        self.write("p/s/subagents/agent-a.jsonl", turn(0, 5000), turn(5000, 90000), turn(5000, 100))
        self.write("p/s/subagents/agent-b.jsonl", turn(0, 7000))
        self.write("p/s/subagents/agent-old.jsonl", turn(0, 999999, day="2026-12-01T00:00:00Z"))
        self.write("p/s.jsonl", turn(0, 500000))
        row = {"agent": "digest", "model": "claude-haiku-5-5", "effort": "low"}
        self.assertEqual(self.report()["runs"], [dict(row, runs=2, first_prompt=7002, largest_prompt=95002)])
        self.assertIn("95002", self.run_script())

    def test_several_folders_are_added_up(self):
        self.write("wsl/p/s.jsonl", call("WebSearch", "1"))
        self.write("win/p/s.jsonl", call("WebSearch", "2"))
        report = self.report(str(self.root / "wsl"), str(self.root / "win"))
        self.assertEqual(report["calls"][0]["calls"], 2)

    def test_broken_lines_are_skipped(self):
        self.write("p/s.jsonl", call("WebSearch", "1"))
        with (self.root / "p/s.jsonl").open("a") as out:
            out.write('{"WebSearch"\n[]\n')
        self.assertEqual(self.report()["calls"][0]["calls"], 1)

    def test_the_text_report_names_tool_and_model(self):
        self.write("p/s.jsonl", call("WebSearch", "1"))
        text = self.run_script()
        self.assertIn("WebSearch", text)
        self.assertIn("claude-opus-5-6", text)

    def test_a_missing_folder_is_an_error(self):
        done = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.root / "none")], capture_output=True, text=True
        )
        self.assertEqual(done.returncode, 2)
        self.assertIn("none", done.stderr)


if __name__ == "__main__":
    unittest.main()
