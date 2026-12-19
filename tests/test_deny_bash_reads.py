import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "deny-bash-reads.py"


def run(command, tool="Bash"):
    payload = json.dumps({"tool_name": tool, "tool_input": {"command": command}})
    return subprocess.run([sys.executable, str(SCRIPT)], input=payload, capture_output=True, text=True)


class DenyBashReadsTest(unittest.TestCase):
    def assertDenied(self, command):
        result = run(command)
        self.assertEqual(result.returncode, 2, command)
        self.assertIn("Read", result.stderr)
        self.assertIn("rtk bypass", result.stderr)

    def assertAllowed(self, command):
        result = run(command)
        self.assertEqual((result.returncode, result.stderr), (0, ""), command)

    def test_plain_reads_are_denied(self):
        for command in [
            "cat a.txt",
            "head -20 a.txt",
            "tail -n 5 a.txt",
            "sed -n '1,20p' a.txt",
            "grep -rn foo src",
            "rg foo",
            "ls -la",
            "find . -name '*.py'",
        ]:
            self.assertDenied(command)

    def test_deny_message_names_bounded_grep_for_sessions_without_grep_tool(self):
        self.assertIn("| head -20", run("grep -n foo a.txt").stderr)
        self.assertAllowed("grep -n foo a.txt | head -20")

    def test_chains_of_reads_are_denied(self):
        self.assertDenied("cat a.txt && grep x b.txt")
        self.assertDenied("cd /tmp; ls; cat a")

    def test_mixed_chains_are_allowed(self):
        self.assertAllowed("cd x && cat a && gh issue view 1")
        self.assertAllowed("git status")
        self.assertAllowed("python3 scripts/check-env.py")

    def test_pipes_stay_allowed(self):
        self.assertAllowed("grep foo a.txt | head -5")
        self.assertAllowed("cat a.txt | wc -l")
        self.assertAllowed("ls | wc -l")

    def test_rtk_bypass_is_the_escape_hatch(self):
        self.assertAllowed("rtk bypass cat a.txt")

    def test_calls_that_change_things_are_allowed(self):
        self.assertAllowed("sed -i 's/a/b/' f")
        self.assertAllowed("sed 's/a/b/' f")
        self.assertAllowed("find . -name '*.pyc' -delete")
        self.assertAllowed("find . -exec rm {} +")
        self.assertAllowed("tail -f log")
        self.assertAllowed("cat a > b")
        self.assertAllowed("cat <<EOF > f\nx\nEOF")

    def test_text_in_quotes_is_not_a_command(self):
        self.assertAllowed("gh issue create --body 'use cat a.txt'")

    def test_powershell_reads_are_denied_in_any_case(self):
        for command in [
            "Get-Content a.txt",
            "gc a.txt -TotalCount 5",
            "type a.txt",
            "Select-String -Path a.txt -Pattern foo",
            "Get-ChildItem -Recurse",
            "gci",
            "dir",
            "cat a.txt; Get-ChildItem",
        ]:
            result = run(command, tool="PowerShell")
            self.assertEqual(result.returncode, 2, command)
            self.assertIn("Read", result.stderr)

    def test_powershell_pipes_waits_writes_and_other_commands_are_allowed(self):
        for command in [
            "Get-Content a.txt | Select-Object -First 5",
            "Get-Content a.txt -Wait",
            "Get-Content a.txt > b.txt",
            "git status",
            "Get-Content a.txt; git status",
            "rtk bypass Get-Content a.txt",
        ]:
            result = run(command, tool="PowerShell")
            self.assertEqual((result.returncode, result.stderr), (0, ""), command)

    def test_other_tools_and_bad_input_are_allowed(self):
        self.assertEqual(run("cat a", tool="Read").returncode, 0)
        bad = subprocess.run([sys.executable, str(SCRIPT)], input="not json", capture_output=True, text=True)
        self.assertEqual(bad.returncode, 0)


if __name__ == "__main__":
    unittest.main()
