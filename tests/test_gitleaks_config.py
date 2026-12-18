"""Check the personal ID rules of .gitleaks.toml with the real gitleaks binary.

Skipped when gitleaks is not installed (set GITLEAKS_BIN to use another path).
Every ID is built at runtime, so no ID-like text is committed.
"""

import os
import shutil
import subprocess
import unittest
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / ".gitleaks.toml"
BINARY = os.environ.get("GITLEAKS_BIN") or shutil.which("gitleaks")


def pan():
    return "".join(["Z", "Z", "Z", "P", "Z", "9", "9", "9", "9", "Z"])


def digits(sep=" "):
    """12 digits in groups of four. Joined at runtime so the file holds no ID-like text."""
    return sep.join(["2345", "6789", "0123"])


def leaks(text):
    result = subprocess.run(
        [BINARY, "stdin", "--config", str(CONFIG), "--no-banner", "--redact", "--log-level", "error"],
        input=text,
        capture_output=True,
        text=True,
    )
    return result.returncode == 1


@unittest.skipUnless(BINARY, "gitleaks is not installed")
class GitleaksConfigTest(unittest.TestCase):
    def test_finds_a_pan(self):
        self.assertTrue(leaks(f"pan {pan()}"))

    def test_finds_an_aadhaar_after_a_keyword_in_any_format(self):
        for number in (digits(), digits(sep="-"), digits(sep="")):
            self.assertTrue(leaks(f"Aadhaar: {number}"), number)
            self.assertTrue(leaks(f"uid {number}"), number)

    def test_finds_a_grouped_aadhaar_without_a_keyword(self):
        self.assertTrue(leaks(f"call {digits()} now"))

    def test_finds_an_ifsc_after_the_keyword(self):
        self.assertTrue(leaks("IFSC: " + "ABCD" + "0" + "123456"))

    def test_finds_a_bank_account_after_a_keyword(self):
        for text in ("a/c no " + "1" * 12, "bank account: " + "9" * 14):
            self.assertTrue(leaks(text), text)

    def test_skips_text_that_is_not_an_id(self):
        for text in (
            "order " + "1" * 12,
            "account 12345",
            "SHA ab12cd34",
            "ABCDE12345",
            "version 13.0.1",
            "ifsc code is required",
        ):
            self.assertFalse(leaks(text), text)

    def test_inline_allow_comment_skips_the_line(self):
        self.assertFalse(leaks(f"pan {pan()}  # gitleaks:allow"))

    def test_default_secret_rules_still_apply(self):
        token = "ghp_" + "".join(["a1B2c3D4e5F6"] * 3)
        self.assertTrue(leaks(f"token = {token}"))


if __name__ == "__main__":
    unittest.main()
