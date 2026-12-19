"""Check the personal ID rules of .gitleaks.toml with the real gitleaks binary.

Skipped when gitleaks is not installed (set GITLEAKS_BIN to use another path).
Every ID is built at runtime, so no ID-like text is committed.
"""

import json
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


def rule_ids(text):
    """The ids of the rules that match text, from the gitleaks JSON report."""
    result = subprocess.run(
        [
            BINARY,
            "stdin",
            "--config",
            str(CONFIG),
            "--no-banner",
            "--redact",
            "--log-level",
            "error",
            "--report-format",
            "json",
            "--report-path",
            "-",
        ],
        input=text,
        capture_output=True,
        text=True,
    )
    return {item["RuleID"] for item in json.loads(result.stdout or "[]")}


def ha_token():
    """A Home Assistant long-lived token has the shape of an HS256 JWT. Built at runtime, so no token-like text is committed."""
    header = "".join(["eyJhbGciOiJIUzI1", "NiIsInR5cCI6IkpXVCJ9"])
    payload = "".join(["eyJpc3MiOiJhYmNkZWYxMjM0", "NTY3ODkwYWJjZGVmMTIzNDU2", "Nzg5MCIsImlhdCI6MTcwMDAw"])
    return ".".join([header, payload, "".join(["Zm9vYmFyYmF6", "cXV4MTIzNDU2Nzg5", "MGFiY2RlZmdoaWo"])])


def google_client_secret():
    return "".join(["GOCSPX", "-", "a1B2c3D4e5F6g7H8", "i9J0k1L2m3N4"])


def google_refresh_token():
    return "".join(["1/", "/0", "gA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0"])


@unittest.skipUnless(BINARY, "gitleaks is not installed")
class HomeAssistantRulesTest(unittest.TestCase):
    """Issue #176: the token, the Google client secret and the refresh token never reach a commit."""

    def test_finds_a_home_assistant_token(self):
        self.assertIn("ha-long-lived-token", rule_ids("HA_TOKEN_READ=" + ha_token()))

    def test_finds_a_token_in_an_authorization_header(self):
        self.assertIn("ha-long-lived-token", rule_ids("curl -H 'Authorization: Bearer %s' x" % ha_token()))

    def test_finds_a_google_client_secret(self):
        self.assertIn(
            "google-oauth-client-secret", rule_ids("GDRIVE_CLIENT_SECRET=" + google_client_secret())
        )

    def test_finds_a_google_refresh_token(self):
        self.assertIn(
            "google-oauth-refresh-token", rule_ids("GDRIVE_REFRESH_TOKEN=" + google_refresh_token())
        )

    def test_names_without_values_are_fine(self):
        text = "HA_TOKEN_READ=\nHA_TOKEN_ADMIN=\nGDRIVE_CLIENT_SECRET=\nGDRIVE_REFRESH_TOKEN=\n"
        self.assertEqual(rule_ids(text), set())

    def test_skips_text_that_is_not_a_token(self):
        for text in ("version 1//2", "Bearer eyJ", "GOCSPX is the prefix", "see https://example.com/a//b"):
            self.assertEqual(rule_ids(text), set(), text)


if __name__ == "__main__":
    unittest.main()
