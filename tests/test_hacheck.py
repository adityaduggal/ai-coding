import contextlib
import socket
import ssl
import sys
import threading
import unittest
from unittest import mock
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


class RedirectHandler(BaseHTTPRequestHandler):
    """Answers every GET with the server's redirect status and target."""

    def do_GET(self):
        self.send_response(self.server.status)
        self.send_header("Location", self.server.location)
        self.end_headers()

    def log_message(self, *args):
        pass


class RecordingHandler(BaseHTTPRequestHandler):
    """The redirect target: keeps the Authorization header of every request."""

    def do_GET(self):
        self.server.seen.append(self.headers.get("Authorization"))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


def fake_dns(table):
    """A getaddrinfo that knows only the names in table. No network."""

    def getaddrinfo(host, port, *args, **kwargs):
        if host not in table:
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 0)) for address in table[host]]

    return mock.patch.object(hacheck.socket, "getaddrinfo", getaddrinfo)


class GarbageHandler(BaseHTTPRequestHandler):
    """Answers with a line that is not HTTP."""

    def do_GET(self):
        self.wfile.write(b"not http\r\n\r\n")

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def rebinding_dns(name, at_check, later):
    """name answers at_check for the two lookups of the check, then later. Yields the addresses connected to."""
    real_lookup, real_connect = socket.getaddrinfo, socket.create_connection
    lookups, connected = [], []

    def getaddrinfo(host, port, *args, **kwargs):
        if host.rstrip(".") != name:
            return real_lookup(host, port, *args, **kwargs)  # an IP literal: no network
        lookups.append(host)
        addresses = at_check if len(lookups) <= 2 else later
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port)) for address in addresses]

    def create_connection(address, *args, **kwargs):
        ip = socket.getaddrinfo(address[0], address[1])[0][4][0]
        connected.append(ip)
        if ip != "127.0.0.1":
            raise OSError("no network in tests")
        return real_connect((ip, address[1]), *args, **kwargs)

    with mock.patch.object(socket, "getaddrinfo", getaddrinfo):
        with mock.patch.object(socket, "create_connection", create_connection):
            yield connected


class IsLanTest(unittest.TestCase):
    def test_private_loopback_and_link_local_addresses_are_lan(self):
        for host in ("192.168.1.10", "10.0.0.5", "172.16.3.4", "127.0.0.1", "169.254.1.1", "::1"):
            self.assertTrue(hacheck.lan_addresses(host), host)

    def test_public_addresses_are_not_lan(self):
        for host in ("8.8.8.8", "1.1.1.1", "2001:4860:4860::8888"):
            self.assertFalse(hacheck.lan_addresses(host), host)

    def test_a_name_with_the_same_private_addresses_with_a_trailing_dot_is_lan(self):
        for name in ("ha", "ha.home.arpa", "homeassistant.local"):
            with fake_dns({name: ["192.168.1.10"], name + ".": ["192.168.1.10"]}):
                self.assertTrue(hacheck.lan_addresses(name), name)

    def test_a_name_that_already_has_a_trailing_dot_is_looked_up_as_it_is(self):
        with fake_dns({"ha.home.arpa.": ["192.168.1.10"]}):
            self.assertTrue(hacheck.lan_addresses("ha.home.arpa."))

    def test_bare_addresses_can_be_a_part_of_the_dotted_addresses(self):
        with fake_dns({"ha.lan": ["192.168.1.10"], "ha.lan.": ["192.168.1.10", "10.0.0.5"]}):
            self.assertTrue(hacheck.lan_addresses("ha.lan"))

    def test_an_answer_from_a_search_domain_is_not_lan(self):
        for name in ("homeasistant", "homeasistant.local", "ha.exmaple.com"):
            with fake_dns({name: ["192.168.1.99"]}):
                self.assertFalse(hacheck.lan_addresses(name), name)

    def test_a_search_domain_address_that_differs_from_the_dotted_one_is_not_lan(self):
        with fake_dns({"ha.lan": ["192.168.1.99"], "ha.lan.": ["192.168.1.10"]}):
            self.assertFalse(hacheck.lan_addresses("ha.lan"))

    def test_a_name_with_a_public_address_is_not_lan(self):
        addresses = ["192.168.1.10", "8.8.8.8"]
        with fake_dns({"ha.example.com": addresses, "ha.example.com.": addresses}):
            self.assertFalse(hacheck.lan_addresses("ha.example.com"))

    def test_a_name_that_does_not_resolve_is_not_lan(self):
        with fake_dns({}):
            for name in ("no-such-host.invalid", "homeassistant.local"):
                self.assertFalse(hacheck.lan_addresses(name), name)

    def test_a_name_that_is_not_a_valid_host_name_is_not_lan(self):
        with mock.patch.object(hacheck.socket, "getaddrinfo", side_effect=UnicodeError("label too long")):
            self.assertFalse(hacheck.lan_addresses("a" * 64))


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

    def serve(self, handler):
        server = HTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def test_a_redirect_is_reported_and_its_target_gets_no_request(self):
        redirect, target = self.serve(RedirectHandler), self.serve(RecordingHandler)
        target.seen = []
        redirect.location = "http://127.0.0.1:%d/api/" % target.server_port
        url = "http://127.0.0.1:%d" % redirect.server_port
        for status in (301, 302, 303, 307, 308):
            redirect.status = status
            lines = hacheck.check({"HA_URL": url, "HA_TOKEN_READ": TOKEN})
            self.assertEqual(lines, ["HA_URL: /api/ answered %d, expected 200" % status])
        self.assertEqual(target.seen, [])

    def check_name(self, scheme="http"):
        url = "%s://ha.test:%d" % (scheme, self.server.server_port)
        return hacheck.check({"HA_URL": url, "HA_TOKEN_READ": TOKEN})

    def test_the_request_goes_only_to_an_address_that_passed_the_check(self):
        with rebinding_dns("ha.test", ["127.0.0.1"], ["8.8.8.8"]) as connected:
            self.assertEqual(self.check_name(), [])
        self.assertEqual(connected, ["127.0.0.1"])

    def test_the_next_checked_address_is_tried(self):
        with rebinding_dns("ha.test", ["10.255.255.1", "127.0.0.1"], ["8.8.8.8"]) as connected:
            self.assertEqual(self.check_name(), [])
        self.assertEqual(connected, ["10.255.255.1", "127.0.0.1"])

    def test_the_host_header_keeps_the_name(self):
        with mock.patch.object(Handler, "do_GET", autospec=True, side_effect=Handler.do_GET) as do_get:
            with rebinding_dns("ha.test", ["127.0.0.1"], ["8.8.8.8"]):
                self.check_name()
        self.assertEqual(do_get.call_args[0][0].headers["Host"], "ha.test:%d" % self.server.server_port)

    def test_https_keeps_the_name_for_the_certificate(self):
        with mock.patch.object(ssl.SSLContext, "wrap_socket", side_effect=OSError("stop")) as wrap:
            with rebinding_dns("ha.test", ["127.0.0.1"], ["8.8.8.8"]) as connected:
                self.assertEqual(self.check_name("https"), ["HA_URL: cannot reach ha.test"])
        self.assertEqual(wrap.call_args[1]["server_hostname"], "ha.test")
        self.assertEqual(connected, ["127.0.0.1"])

    def test_a_name_that_fails_the_check_gets_no_request(self):
        with rebinding_dns("ha.test", ["8.8.8.8"], ["127.0.0.1"]) as connected:
            self.assertEqual(self.check_name(), ["HA_URL: ha.test is not a LAN address"])
        self.assertEqual(connected, [])

    def test_an_answer_that_is_not_http_is_one_line(self):
        server = self.serve(GarbageHandler)
        url = "http://127.0.0.1:%d" % server.server_port
        self.assertEqual(
            hacheck.check({"HA_URL": url, "HA_TOKEN_READ": TOKEN}), ["HA_URL: cannot reach 127.0.0.1"]
        )

    def test_a_bad_port_or_a_password_in_the_url_is_one_line_without_url_parts(self):
        for url in ("http://127.0.0.1:secretport", "http://user:secretpass@127.0.0.1:8123"):
            lines = hacheck.check({"HA_URL": url, "HA_TOKEN_READ": TOKEN})
            self.assertEqual(lines, ["HA_URL: cannot reach 127.0.0.1"])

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
