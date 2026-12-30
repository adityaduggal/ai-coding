import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "setup-telegram.py"
spec = importlib.util.spec_from_file_location("setup_telegram", SCRIPT)
setup_telegram = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup_telegram)

TOKEN = "123456789:" + "A" * 35


def message(number, name, kind="private"):
    return {"message": {"chat": {"id": number, "type": kind, "username": name}}}


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / ".config" / "aic-loop" / "telegram.env"
        self.updates = [message(42, "me")]
        self.calls = []
        self.fails = None
        for patcher in (
            mock.patch.dict(os.environ, HOME=tmp.name),
            mock.patch.object(setup_telegram.notify, "call", self.call),
            mock.patch.object(setup_telegram.sys, "stdin", mock.Mock(isatty=lambda: True)),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def call(self, token, method, **fields):
        self.calls.append((method, fields))
        if method == self.fails:
            raise ValueError("https://api.telegram.org/bot%s/x" % token)
        answers = {"getMe": {"username": "my_bot"}, "getUpdates": self.updates, "sendMessage": {}}
        return json.dumps({"ok": True, "result": answers[method]})

    def run_script(self, *answers, token=TOKEN):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            with mock.patch("builtins.input", side_effect=answers):
                with mock.patch.object(setup_telegram.getpass, "getpass", return_value=token):
                    code = setup_telegram.main()
        self.assertNotIn(token, out.getvalue())
        return code, out.getvalue()

    def test_it_finds_the_chat_sends_a_test_and_saves_a_private_file(self):
        code, text = self.run_script("", "y")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.calls[-1][0], "sendMessage")
        self.assertEqual(self.calls[-1][1]["chat_id"], 42)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(setup_telegram.notify.credentials(), (TOKEN, "42"))

    def test_with_more_chats_the_owner_chooses(self):
        self.updates = [message(7, "stranger"), message(42, "me"), message(-5, "group", "group")]
        self.assertEqual(self.run_script("", "2")[0], 0)
        self.assertEqual(setup_telegram.notify.credentials()[1], "42")

    def test_one_chat_of_a_stranger_is_not_taken(self):
        self.updates = [message(7, "stranger")]
        code, text = self.run_script("", "")
        self.assertEqual(code, 1)
        self.assertFalse(self.path.exists())

    def test_a_failure_saves_nothing_and_hides_the_token(self):
        for method in ("getMe", "getUpdates", "sendMessage"):
            self.fails = method
            code, text = self.run_script("", "y")
            self.assertEqual(code, 1)
            self.assertIn(method, text)
            self.assertFalse(self.path.exists())

    def test_a_wrong_token_or_no_message_stops(self):
        self.assertEqual(self.run_script(token="hello")[0], 1)
        self.assertEqual(self.calls, [])
        self.updates = []
        self.assertIn("no message", self.run_script("")[1])

    def test_an_old_file_stays_without_a_yes(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("old")
        self.assertEqual(self.run_script("")[0], 1)
        self.assertEqual(self.path.read_text(), "old")
        self.assertEqual(self.run_script("y", "", "y")[0], 0)
        self.assertNotEqual(self.path.read_text(), "old")

    def test_an_agent_without_a_terminal_cannot_run_it(self):
        done = subprocess.run(
            [sys.executable, str(SCRIPT)], capture_output=True, text=True, stdin=subprocess.DEVNULL
        )
        self.assertEqual(done.returncode, 1)
        self.assertIn("your own terminal", done.stderr)


if __name__ == "__main__":
    unittest.main()
