"""Check the Home Assistant server of a home-assistant repo (docs/specs/home-assistant-repo-type.md).

HA_URL must be a LAN host, and the read token must open /api/. Every failure is
one fixed line: no line holds a token, and no exception text is passed on.
Python 3.8, no third-party dependencies.
"""

import http.client
import ipaddress
import socket
import urllib.error
import urllib.request
from urllib.parse import urlparse

TIMEOUT = 5


def lan_addresses(host):
    """The addresses to connect to when host is on the LAN, else an empty list.

    On the LAN: a private, loopback or link-local address, or a name that
    resolves only to those. A DNS search domain can answer any name. So every
    address of the name must also be an answer for the name with a trailing
    dot, which gets no search domain.
    """
    try:
        return [host.strip("[]")] if ipaddress.ip_address(host.strip("[]")).is_private else []
    except ValueError:
        pass
    try:
        found = lookup(host)
        dotted = lookup(host if host.endswith(".") else host + ".")
    except (OSError, ValueError):
        return []
    plain = {address.split("%")[0] for address in found}
    if not plain <= {address.split("%")[0] for address in dotted}:
        return []
    return found if all(ipaddress.ip_address(address).is_private for address in plain) else []


def lookup(name):
    """The addresses of a name, in the order of the resolver."""
    return list(dict.fromkeys(item[4][0] for item in socket.getaddrinfo(name, None)))


def pinned(connection_class, addresses):
    """A connection_class that connects only to addresses. Host header and TLS SNI keep the name."""

    def connect(address, *args):
        failure = OSError("no checked address")
        for checked in addresses:
            try:
                return socket.create_connection((checked, address[1]), *args)
            except OSError as error:
                failure = error
        raise failure

    def build(host, **kwargs):
        connection = connection_class(host, **kwargs)
        connection._create_connection = connect  # http.client has no public hook for this
        return connection

    return build


class PinnedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, addresses):
        super().__init__()
        self.addresses = addresses

    def http_open(self, req):
        return self.do_open(pinned(http.client.HTTPConnection, self.addresses), req)


class PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, addresses):
        super().__init__()
        self.addresses = addresses

    def https_open(self, req):
        return self.do_open(pinned(http.client.HTTPSConnection, self.addresses), req)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Keeps a 3xx as the answer: a followed redirect takes the token to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def probe(url, token, addresses):
    """HTTP status of GET <url>/api/ with the token, or None when the server cannot be reached.

    addresses: the result of lan_addresses() for the host of url.
    """
    request = urllib.request.Request(url.rstrip("/") + "/api/", headers={"Authorization": "Bearer " + token})
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),  # a LAN server needs no proxy
        NoRedirect,
        PinnedHTTPHandler(addresses),
        PinnedHTTPSHandler(addresses),
    )
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (http.client.HTTPException, OSError, ValueError):  # URLError is an OSError
        return None


def check(values):
    """Failure lines for HA_URL and HA_TOKEN_READ. Empty when the server answers to the token."""
    url = urlparse(values["HA_URL"])
    if url.scheme not in ("http", "https") or not url.hostname:
        return ["HA_URL: must be a URL such as http://homeassistant.local:8123"]
    addresses = lan_addresses(url.hostname)
    if not addresses:
        return ["HA_URL: %s is not a LAN address" % url.hostname]
    status = probe(values["HA_URL"], values["HA_TOKEN_READ"], addresses)
    if status is None:
        return ["HA_URL: cannot reach %s" % url.hostname]
    if status in (401, 403):
        return ["HA_TOKEN_READ: Home Assistant refused the token"]
    if status != 200:
        return ["HA_URL: /api/ answered %d, expected 200" % status]
    return []
