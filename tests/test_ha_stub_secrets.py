import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "ha-stub-secrets.py"


def run(config):
    return subprocess.run([sys.executable, str(SCRIPT), str(config)], capture_output=True, text=True)


class StubSecretsTest(unittest.TestCase):
    """CI needs a secrets.yaml so that check_config can read every !secret (issue #178)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = self.config / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def keys(self):
        lines = (self.config / "secrets.yaml").read_text().splitlines()
        return dict(line.split(": ", 1) for line in lines if ": " in line)

    def test_writes_a_stub_for_each_secret(self):
        self.write("configuration.yaml", "api_key: !secret api_key\nhost: !secret  nas_host\n")
        self.assertEqual(run(self.config).returncode, 0)
        self.assertEqual(self.keys(), {"api_key": "stub", "nas_host": "stub"})

    def test_reads_nested_files(self):
        self.write("configuration.yaml", "automation: !include automations.yaml\n")
        self.write("packages/a/b.yaml", "token: !secret deep_token  # comment\n")
        run(self.config)
        self.assertEqual(self.keys(), {"deep_token": "stub"})

    def test_keeps_an_existing_key(self):
        self.write("configuration.yaml", "a: !secret one\nb: !secret two\n")
        self.write("secrets.yaml", "one: real-value\n")
        run(self.config)
        self.assertEqual(self.keys(), {"one": "real-value", "two": "stub"})

    def test_a_second_run_changes_nothing(self):
        self.write("configuration.yaml", "a: !secret one\n")
        run(self.config)
        first = (self.config / "secrets.yaml").read_text()
        result = run(self.config)
        self.assertEqual((self.config / "secrets.yaml").read_text(), first)
        self.assertEqual(result.stdout.strip(), "secrets.yaml: nothing to add")

    def test_no_secret_writes_no_file(self):
        self.write("configuration.yaml", "homeassistant:\n  name: Home\n")
        run(self.config)
        self.assertFalse((self.config / "secrets.yaml").exists())

    def test_skips_hidden_folders_and_the_secrets_file(self):
        self.write("configuration.yaml", "a: !secret one\n")
        self.write(".storage/x.yaml", "a: !secret hidden\n")
        self.write("secrets.yaml", "# !secret in_a_comment_of_secrets\n")
        run(self.config)
        self.assertEqual(self.keys(), {"one": "stub"})

    def test_a_missing_folder_fails(self):
        result = run(self.config / "nope")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not a folder", result.stderr + result.stdout)

    def test_never_prints_a_real_value(self):
        self.write("configuration.yaml", "a: !secret one\n")
        self.write("secrets.yaml", "other: hunter2-real\n")
        result = run(self.config)
        self.assertNotIn("hunter2", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
