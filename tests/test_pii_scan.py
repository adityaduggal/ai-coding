import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "pii-scan.py"
spec = importlib.util.spec_from_file_location("pii_scan", SCRIPT)
pii = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pii)
PATTERNS = pii.load()


def aadhaar_like():
	"""A checksum-valid 12-digit number, built at runtime so no ID is committed."""
	base = "9" * 11
	for digit in "0123456789":
		if pii.verhoeff(base + digit):
			return f"{base[:4]} {base[4:8]} {base[8:]}{digit}"
	raise AssertionError("no check digit found")


def pan_like():
	return "".join(["Z", "Z", "Z", "P", "Z", "9", "9", "9", "9", "Z"])


class PiiScanTest(unittest.TestCase):
	def test_inline_pattern_tests_pass(self):
		self.assertEqual(pii.run_tests(PATTERNS), 0)

	def test_finds_aadhaar_with_valid_checksum(self):
		self.assertTrue(pii.scan_text(f"id {aadhaar_like()}", PATTERNS))

	def test_skips_aadhaar_with_bad_checksum(self):
		number = aadhaar_like()
		bad = number[:-1] + str((int(number[-1]) + 1) % 10)
		self.assertFalse(pii.scan_text(f"id {bad}", PATTERNS))

	def test_finds_pan(self):
		self.assertTrue(pii.scan_text(f"pan {pan_like()}", PATTERNS))

	def test_finds_bank_account_only_next_to_keyword(self):
		digits = "1" * 12  # an Aadhaar number never starts with 1, so only the bank pattern can match
		self.assertTrue(pii.scan_text(f"Bank account no: {digits}", PATTERNS))
		self.assertTrue(pii.scan_text(f"A/c {digits}", PATTERNS))
		self.assertFalse(pii.scan_text(f"invoice {digits}", PATTERNS))

	def test_ignore_marker(self):
		self.assertFalse(pii.scan_text(f"pan {pan_like()}  # pii-scan: ignore", PATTERNS))

	def test_output_never_prints_the_number(self):
		with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
			f.write(f"pan {pan_like()}\n")
		result = subprocess.run([sys.executable, str(SCRIPT), f.name], capture_output=True, text=True)
		self.assertEqual(result.returncode, 1)
		self.assertNotIn(pan_like(), result.stdout)
		Path(f.name).unlink()

	def test_patterns_file_has_no_findings(self):
		text = (ROOT / "standards" / "pii.json").read_text()
		self.assertFalse(pii.scan_text(text, PATTERNS))
		self.assertNotIn('"find"', text)


if __name__ == "__main__":
	unittest.main()
