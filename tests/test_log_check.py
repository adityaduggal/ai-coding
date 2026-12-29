import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "log-check.py"
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import logsize  # noqa: E402

MB = 1024 * 1024


class LogCheckTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.logs = self.home / "log"
        self.logs.mkdir()

    def write(self, name, megabytes):
        """A sparse file: it has the size, and uses no disk."""
        path = self.logs / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as log:
            log.truncate(int(megabytes * MB))

    def findings(self):
        return "\n".join(logsize.findings([self.logs]))

    def run_script(self, *args):
        env = dict(os.environ, HOME=str(self.home), AIC_LOG_DIRS=str(self.logs))
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)

    def test_small_logs_are_fine(self):
        self.write("syslog", 10)
        self.write("journal/x/system.journal", 113)
        for number in range(30):
            self.write("small-%d.log" % number, 0.1)
        self.assertEqual(self.findings(), "")

    def test_big_journal(self):
        self.write("journal/x/system.journal", 150)
        self.write("journal/x/user-1000.journal", 60)
        text = self.findings()
        self.assertIn("210 MB", text)
        self.assertIn("sudo journalctl --vacuum-size=100M", text)
        self.assertEqual(len(text.splitlines()), 1, "a journal file is not also a big file")

    def test_many_files_of_one_program_mean_a_restart_loop(self):
        for number in range(25):
            self.write("Xorg.pid-%d.log" % (1000 + number), 10)
        text = self.findings()
        self.assertIn("25 files", text)
        self.assertIn("sudo systemctl disable --now gdm", text)
        self.assertEqual(len(text.splitlines()), 1)

    def test_unknown_program_in_a_loop_gets_no_delete_command(self):
        for number in range(25):
            self.write("other-%d.log" % number, 10)
        text = self.findings()
        self.assertIn("other-*.log", text)
        self.assertNotIn("sudo rm", text)

    def test_one_big_file(self):
        self.write("worker.log", 60)
        self.assertIn("worker.log: 60 MB", self.findings())

    def test_big_bench_log_gets_the_logrotate_command(self):
        (self.home / "sites").mkdir()
        bench_logs = self.home / "logs"
        self.logs.rename(bench_logs)
        self.logs = bench_logs
        self.write("worker.log", 60)
        self.assertIn("log-check.py --logrotate | sudo tee /etc/logrotate.d/frappe-bench", self.findings())

    def test_missing_folder(self):
        self.assertEqual(logsize.findings([self.home / "none"]), [])

    def test_script_shows_before_and_after(self):
        self.write("worker.log", 60)
        first = self.run_script()
        self.assertEqual(first.returncode, 1, first.stderr)
        self.assertIn("log: 60 MB\n", first.stdout)
        self.write("worker.log", 5)
        second = self.run_script()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertRegex(second.stdout, r"log: 5 MB \(was 60 MB on .+\)")

    def test_hook_checks_once_a_day(self):
        self.write("worker.log", 60)
        self.assertIn("worker.log", self.run_script("--daily").stdout)
        self.assertEqual(self.run_script("--daily").stdout, "")

    def test_damaged_state_does_not_stop_the_check(self):
        self.run_script()
        (state,) = self.home.glob(".local/state/ai-coding/*.json")
        for damaged in ("{", "[]", '{"at": "x", "sizes": 3}'):
            state.write_text(damaged)
            result = self.run_script("--daily")
            self.assertEqual((result.returncode, result.stderr), (0, ""))
            self.assertIn("at", json.loads(state.read_text()))

    def test_logrotate_config_for_each_bench(self):
        (self.home / "v12" / "sites").mkdir(parents=True)
        (self.home / "v12" / "logs").mkdir()
        (self.home / "other" / "logs").mkdir(parents=True)
        text = self.run_script("--logrotate").stdout
        self.assertIn("%s/v12/logs/*.log {" % self.home.resolve(), text)
        self.assertNotIn("other", text)
        for line in ("size 10M", "rotate 5", "compress", "copytruncate"):
            self.assertIn("\t%s\n" % line, text)


if __name__ == "__main__":
    unittest.main()
