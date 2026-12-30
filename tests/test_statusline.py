import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "statusline.py"


class AgentsPartTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.transcript = Path(self.tmp.name) / "session.jsonl"
        self.agents = Path(self.tmp.name) / "session" / "subagents"
        self.agents.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def add_agent(self, run, name, model, effort, finished=False, age=0):
        meta = {"agentType": name, "model": model}
        if finished:
            meta["finished"] = True
        (self.agents / ("agent-%s.meta.json" % run)).write_text(json.dumps(meta))
        rows = [{"type": "user"}, {"type": "assistant", "effort": effort, "message": {"model": model}}]
        path = self.agents / ("agent-%s.jsonl" % run)
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        when = path.stat().st_mtime - age
        os.utime(path, (when, when))

    def line(self, **data):
        data = dict({"transcript_path": str(self.transcript), "model": {"display_name": "Opus 5.6"}}, **data)
        env = dict(os.environ, NO_COLOR="1")
        done = subprocess.run(
            [sys.executable, str(SCRIPT)], input=json.dumps(data), capture_output=True, text=True, env=env
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def test_shows_the_use_of_the_plan_limits(self):
        limits = {"five_hour": {"used_percentage": 23.4}, "seven_day": {"used_percentage": 86}}
        self.assertIn("| 5h 23% week 86%", self.line(rate_limits=limits))

    def test_shows_the_one_limit_that_is_there(self):
        self.assertIn("| week 86%", self.line(rate_limits={"seven_day": {"used_percentage": 86}}))

    def test_no_limits_without_data(self):
        self.assertNotIn("week", self.line())

    def test_shows_model_and_effort_of_each_agent(self):
        self.add_agent("a", "digest", "claude-haiku-5-5", "low")
        self.add_agent("b", "builder", "claude-sonnet-5-6", "medium", finished=True, age=5)
        line = self.line()
        self.assertIn("agents: digest haiku-5-5/low, builder sonnet-5-6/medium (done)", line)
        self.assertEqual(len(line.splitlines()), 1)

    def test_shows_the_three_latest(self):
        for age, run in enumerate("abcd"):
            self.add_agent(run, "agent" + run, "claude-haiku-5-5", "low", age=age)
        line = self.line()
        self.assertIn("agentc", line)
        self.assertNotIn("agentd", line)

    def test_an_old_agent_is_not_shown(self):
        self.add_agent("a", "digest", "claude-haiku-5-5", "low", age=601)
        self.assertNotIn("agents:", self.line())

    def test_no_agents_and_no_transcript(self):
        self.assertNotIn("agents:", self.line())
        self.assertNotIn("agents:", self.line(transcript_path=None))

    def test_an_agent_without_an_answer_yet_shows_the_model(self):
        self.add_agent("a", "digest", "claude-haiku-5-5", "low")
        (self.agents / "agent-a.jsonl").write_text('{"type": "user"}\nbroken\n')
        self.assertIn("digest haiku-5-5", self.line())

    def test_a_damaged_meta_file_is_skipped(self):
        self.add_agent("a", "digest", "claude-haiku-5-5", "low")
        (self.agents / "agent-a.meta.json").write_text("{")
        self.assertNotIn("agents:", self.line())


if __name__ == "__main__":
    unittest.main()
