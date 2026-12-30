import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "bash-read-audit.py"


def use(id, name, **input):
    return {
        "type": "assistant",
        "message": {"content": [{"type": "tool_use", "id": id, "name": name, "input": input}]},
    }


def result(id, text):
    return {
        "type": "user",
        "message": {"content": [{"type": "tool_result", "tool_use_id": id, "content": text}]},
    }


class AuditTest(unittest.TestCase):
    def test_counts_reads_other_calls_and_replies(self):
        records = [
            use("1", "Bash", command="cat a.txt"),
            result("1", "x" * 400),
            use("1", "Bash", command="cat a.txt"),  # a streamed duplicate
            use("2", "Bash", command="cd d && cat a && gh issue view 1"),
            result("2", [{"type": "text", "text": "y" * 80}]),
            use("3", "Read", file_path="/a"),
            result("3", "z" * 40),
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "w" * 20}]}},
            {"type": "api-request-blob", "message": {"content": [{"type": "text", "text": "ignored"}]}},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "p").mkdir()
            (Path(tmp) / "p" / "s1.jsonl").write_text(
                "\n".join(json.dumps(r) for r in records) + "\nnot json\n"
            )
            out = subprocess.run(
                [sys.executable, str(SCRIPT), tmp, "--json"], capture_output=True, text=True, check=True
            ).stdout
        total = json.loads(out)["total"]
        self.assertEqual(total["read"], [1, 100])
        self.assertEqual(total["other"], [1, 20])
        self.assertEqual(total["Read"], [1, 10])
        self.assertEqual(total["reply"], 5)
        self.assertEqual(total["sessions"], 1)

    def test_since_leaves_out_older_records(self):
        old = dict(use("1", "Bash", command="cat a"), timestamp="2026-12-10T23:00:00Z")
        new = dict(use("2", "Bash", command="cat b"), timestamp="2026-12-12T01:00:00Z")
        records = [
            old,
            dict(result("1", "x" * 400), timestamp="2026-12-10T23:00:01Z"),
            new,
            dict(result("2", "y" * 40), timestamp="2026-12-12T01:00:01Z"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "s1.jsonl").write_text("\n".join(json.dumps(r) for r in records))
            (Path(tmp) / "s0.jsonl").write_text(json.dumps(old))
            out = subprocess.run(
                [sys.executable, str(SCRIPT), tmp, "--since", "2026-12-12", "--json"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        total = json.loads(out)["total"]
        self.assertEqual(total["read"], [1, 10])
        self.assertEqual(total["sessions"], 1)


if __name__ == "__main__":
    unittest.main()
