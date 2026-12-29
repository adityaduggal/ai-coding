import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import claude_login  # noqa: E402

EXPIRES = "2027-01-04T17:02:19.835Z"
EXPIRES_AT = int(datetime(2027, 1, 4, 17, 2, 19, tzinfo=timezone.utc).timestamp())
THREE_DAYS = 3 * 86400


class LoginWarningTest(unittest.TestCase):
    def warning(self, now, **status):
        return claude_login.warning({"loggedIn": True, "loginExpiresAt": EXPIRES, **status}, now)

    def test_warns_in_the_last_three_days(self):
        self.assertIsNone(self.warning(EXPIRES_AT - THREE_DAYS - 1))
        text = self.warning(EXPIRES_AT - THREE_DAYS)
        self.assertIn("claude auth login", text)
        self.assertEqual(text, self.warning(EXPIRES_AT - 60), "same text, so one alert a day")

    def test_login_without_an_end_date(self):
        self.assertIsNone(self.warning(EXPIRES_AT, loginExpiresAt=None))

    def test_logged_out(self):
        with self.assertRaisesRegex(claude_login.LoginError, "claude auth login"):
            self.warning(0, loggedIn=False)

    def test_date_that_cannot_be_read(self):
        with self.assertRaisesRegex(claude_login.LoginError, "soon"):
            self.warning(0, loginExpiresAt="soon")


if __name__ == "__main__":
    unittest.main()
