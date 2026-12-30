import contextlib
import io
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import notify  # noqa: E402

DAY = 86400


class NotifyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.state = self.base / "state" / "alerts.json"
        self.config = self.base / ".config" / "aic-loop" / "telegram.env"
        self.config.parent.mkdir(parents=True)
        self.config.write_text("TELEGRAM_BOT_TOKEN=secret-token\nTELEGRAM_CHAT_ID=42\n")
        env = mock.patch.dict(os.environ, HOME=str(self.base))
        env.start()
        self.addCleanup(env.stop)
        fallback = mock.patch.object(notify, "FALLBACK", self.base / "memory.json", create=True)
        fallback.start()
        self.addCleanup(fallback.stop)
        patch = mock.patch.object(notify.urllib.request, "urlopen")
        self.urlopen = patch.start()
        self.addCleanup(patch.stop)

    def alert(self, text, now=0):
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            sent = notify.alert(text, now, self.state)
        return sent, stderr.getvalue()

    def test_sends_the_text_to_the_chat(self):
        self.assertEqual(self.alert("login expires"), (True, ""))
        url = self.urlopen.call_args[0][0]
        body = urllib.parse.parse_qs(self.urlopen.call_args[1]["data"].decode())
        self.assertEqual(url, "https://api.telegram.org/botsecret-token/sendMessage")
        self.assertRegex(body.pop("text")[0], r"^login expires\n🕐 \d\d:\d\d \w+$")
        self.assertEqual(
            body, {"chat_id": ["42"], "parse_mode": ["HTML"], "disable_web_page_preview": ["true"]}
        )

    def test_a_message_has_a_headline_one_fact_on_each_line_and_links(self):
        ref = notify.number_link("o/r", "pull", 5)
        message = notify.compose("merged", [notify.joined("PR ", ref, ": a <b>"), "x & y"])
        self.assertEqual(
            message.splitlines(),
            [
                "🔀 <b>Merged</b>",
                'PR <a href="https://github.com/o/r/pull/5">#5</a>: a &lt;b&gt;',
                "x &amp; y",
            ],
        )

    def test_same_text_only_once_a_day(self):
        self.alert("a", now=0)
        self.alert("a", now=DAY - 1)
        self.assertEqual(self.urlopen.call_count, 1)
        self.alert("b", now=DAY - 1)
        self.alert("a", now=DAY)
        self.assertEqual(self.urlopen.call_count, 3)

    def test_failed_message_is_tried_again_and_does_not_show_the_token(self):
        self.urlopen.side_effect = urllib.error.URLError("secret-token")
        sent, stderr = self.alert("a")
        self.assertFalse(sent)
        self.assertIn("Telegram", stderr)
        self.assertNotIn("secret-token", stderr)
        self.urlopen.side_effect = None
        self.assertTrue(self.alert("a", now=1)[0])

    def test_not_set_up(self):
        self.config.unlink()
        sent, stderr = self.alert("a")
        self.assertFalse(sent)
        self.assertIn("telegram.env", stderr)
        self.urlopen.assert_not_called()

    def test_times_are_in_the_timezone_of_the_machine(self):
        with mock.patch.dict(os.environ, TZ="Asia/Kolkata"):
            notify.time.tzset()
            self.addCleanup(notify.time.tzset)
            self.assertEqual(notify.local_time("2026-12-30T05:03:12Z"), "2026-12-30 10:33 IST")
            self.assertEqual(notify.local_time(1798606992), "2026-12-30 10:33 IST")

    def test_damaged_state_does_not_stop_the_alert(self):
        self.state.parent.mkdir()
        for damaged in (b"\xff\xfe", b"[]", b'{"a": "x"}'):
            with self.subTest(damaged):
                self.state.write_bytes(damaged)
                self.assertTrue(self.alert("a")[0])

    def test_state_that_cannot_be_written_does_not_repeat_the_alert(self):
        self.state.parent.write_text("a file, not a folder")
        self.assertTrue(self.alert("a")[0])
        self.assertFalse(self.alert("a", now=1)[0])
        self.assertEqual(self.urlopen.call_count, 1)

    def test_no_place_for_the_state_does_not_stop_the_alert(self):
        self.state.parent.write_text("a file, not a folder")
        notify.FALLBACK = self.state
        self.assertTrue(self.alert("a")[0])


if __name__ == "__main__":
    unittest.main()
