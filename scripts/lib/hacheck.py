"""Check the Home Assistant server of a home-assistant repo (docs/specs/home-assistant-repo-type.md).

HA_URL must be a LAN host, and the read token must open /api/. Every failure is
one fixed line: no line holds a token, and no exception text is passed on.
Python 3.8, no third-party dependencies.
"""

import ipaddress
import socket
import urllib.error
import urllib.request
from urllib.parse import urlparse

TIMEOUT = 5


def is_lan(host):
    """True for a private, loopback or link-local address, or a name that resolves only to those.

    A DNS search domain can answer any name. So every address of the name must
    also be an answer for the name with a trailing dot, which gets no search domain.
    """
    try:
        return ipaddress.ip_address(host.strip("[]")).is_private
    except ValueError:
        pass
    try:
        found = lookup(host)
        dotted = lookup(host if host.endswith(".") else host + ".")
    except (OSError, ValueError):
        return False
    return (
        bool(found) and found <= dotted and all(ipaddress.ip_address(address).is_private for address in found)
    )


def lookup(name):
    """The addresses of a name, without IPv6 zones."""
    return {item[4][0].split("%")[0] for item in socket.getaddrinfo(name, None)}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Keeps a 3xx as the answer: a followed redirect takes the token to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def probe(url, token):
    """HTTP status of GET <url>/api/ with the token, or None when the server cannot be reached."""
    request = urllib.request.Request(url.rstrip("/") + "/api/", headers={"Authorization": "Bearer " + token})
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), NoRedirect
    )  # a LAN server needs no proxy
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, OSError, ValueError):
        return None


def check(values):
    """Failure lines for HA_URL and HA_TOKEN_READ. Empty when the server answers to the token."""
    url = urlparse(values["HA_URL"])
    if url.scheme not in ("http", "https") or not url.hostname:
        return ["HA_URL: must be a URL such as http://homeassistant.local:8123"]
    if not is_lan(url.hostname):
        return ["HA_URL: %s is not a LAN address" % url.hostname]
    status = probe(values["HA_URL"], values["HA_TOKEN_READ"])
    if status is None:
        return ["HA_URL: cannot reach %s" % url.hostname]
    if status in (401, 403):
        return ["HA_TOKEN_READ: Home Assistant refused the token"]
    if status != 200:
        return ["HA_URL: /api/ answered %d, expected 200" % status]
    return []
