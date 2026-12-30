import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check-requirements.py"


class CheckRequirementsTest(unittest.TestCase):
    def check(self, app, *upstreams):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for index, text in enumerate((app,) + upstreams):
                paths.append(Path(tmp) / ("%d.txt" % index))
                paths[-1].write_text(text)
            command = [sys.executable, str(SCRIPT), str(paths[0]), "--upstream", *map(str, paths[1:])]
            return subprocess.run(command, capture_output=True, text=True, timeout=30)

    def test_matching_pins_pass(self):
        result = self.check("requests==2.25.1\nnum2words\n", "requests~=2.25.0\nnum2words==0.5.10\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_app_pin_outside_upstream_range_fails(self):
        result = self.check("Requests==3.0.0\n", "requests~=2.25.0  # http\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("requests: app ==3.0.0, 1.txt ~=2.25.0", result.stdout)

    def test_upstream_pin_outside_app_range_fails(self):
        result = self.check("Pillow>=9\n", "click\n", "pillow==8.0.0\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("2.txt ==8.0.0", result.stdout)

    def test_two_ranges_are_not_compared(self):
        self.assertEqual(self.check("six>=2\n", "six<1\n").returncode, 0)

    def test_options_urls_and_false_markers_are_skipped(self):
        app = "-e .\ngit+https://github.com/a/b.git#egg=b\nsix==1.0; python_version < '2'\n"
        self.assertEqual(self.check(app, "six==2.0\n").returncode, 0)

    def test_missing_file_is_an_error(self):
        command = [sys.executable, str(SCRIPT), "/no/such/file"]
        self.assertEqual(subprocess.run(command, capture_output=True, timeout=30).returncode, 2)


if __name__ == "__main__":
    unittest.main()
