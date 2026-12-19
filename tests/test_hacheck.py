import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "lib"))
import hacheck  # noqa: E402

TOKEN = "eyJsecret.token.value"


class Handler(BaseHTTPRequestHandler):
    """A fake Home Assistant: /api/ answers 200 to the right token, else 401."""

    def do_GET(self):
        ok = self.path == "/api/" and self.headers.get("Authorization") == "Bearer " + TOKEN
        self.send_response(200 if ok else 401)
        self.end_headers()
        self.wfile.write(b'{"message": "API running."}' if ok else b"")

    def log_message(self, *args):
        pass


class IsLanTest(unittest.TestCase):
    def test_private_loopback_and_link_local_addresses_are_lan(self):
        for host in ("192.168.1.10", "10.0.0.5", "172.16.3.4", "127.0.0.1", "169.254.1.1", "::1"):
            self.assertTrue(hacheck.is_lan(host), host)

    def test_public_addresses_are_not_lan(self):
        for host in ("8.8.8.8", "1.1.1.1", "2001:4860:4860::8888"):
            self.assertFalse(hacheck.is_lan(host), host)

    def test_local_names_are_lan_without_a_lookup(self):
        self.assertTrue(hacheck.is_lan("homeassistant.local"))

    def test_a_name_that_does_not_resolve_is_not_lan(self):
        self.assertFalse(hacheck.is_lan("no-such-host.invalid"))


class CheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.url = "http://127.0.0.1:%d" % cls.server.server_port
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_good_url_and_token_print_nothing(self):
        self.assertEqual(hacheck.check({"HA_URL": self.url, "HA_TOKEN_READ": TOKEN}), [])

    def test_trailing_slash_is_fine(self):
        self.assertEqual(hacheck.check({"HA_URL": self.url + "/", "HA_TOKEN_READ": TOKEN}), [])

    def test_wrong_token_is_one_line_without_the_token(self):
        lines = hacheck.check({"HA_URL": self.url, "HA_TOKEN_READ": "wrong-token-value"})
        self.assertEqual(len(lines), 1)
        self.assertIn("HA_TOKEN_READ", lines[0])
        self.assertNotIn("wrong-token-value", lines[0])

    def test_public_url_fails_before_any_request(self):
        lines = hacheck.check({"HA_URL": "http://8.8.8.8:8123", "HA_TOKEN_READ": TOKEN})
        self.assertEqual(lines, ["HA_URL: 8.8.8.8 is not a LAN address"])

    def test_unreachable_server_is_one_line(self):
        lines = hacheck.check({"HA_URL": "http://127.0.0.1:9", "HA_TOKEN_READ": TOKEN})
        self.assertEqual(lines, ["HA_URL: cannot reach 127.0.0.1"])

    def test_not_a_url_is_one_line(self):
        lines = hacheck.check({"HA_URL": "homeassistant.local:8123", "HA_TOKEN_READ": TOKEN})
        self.assertEqual(len(lines), 1)
        self.assertIn("HA_URL", lines[0])

    def test_no_output_line_holds_the_token(self):
        cases = (
            {"HA_URL": "http://8.8.8.8", "HA_TOKEN_READ": TOKEN},
            {"HA_URL": "x", "HA_TOKEN_READ": TOKEN},
        )
        for values in cases:
            self.assertNotIn(TOKEN, "\n".join(hacheck.check(values)))


if __name__ == "__main__":
    unittest.main()
