"""Read a page of a stranger: http and https only, public addresses only, within limits.

A link in a course file is data that anybody may have written, and a server answers what it likes.
So the name is resolved here, every address must be public, and the connection goes to the address
that was checked (a second look-up could answer another one). A redirect is checked the same way.
The size and the time of an answer are limited. No proxy of the environment is used.
"""

from __future__ import annotations

import contextlib
import http.client
import ipaddress
import socket
import ssl
import threading
import time
import urllib.parse
from typing import NamedTuple, final, override

SCHEMES = {"http": 80, "https": 443}
MOST_BYTES = 5_000_000
MOST_SECONDS = 30.0
CONNECT_SECONDS = 10.0
MOST_REDIRECTS = 5
REDIRECTS = {301, 302, 303, 307, 308}
BAD_STATUS = 400
# The well-known prefix that carries an IPv4 address inside an IPv6 one.
NAT64 = ipaddress.ip_network("64:ff9b::/96")
# What may stand unescaped in a request line.
SAFE = "/%:@!$&'()*+,;=-._~?[]"


class FetchError(Exception):
    """Why a page was not read."""


class Page(NamedTuple):
    """An answer: where it came from after the redirects, its type and its bytes."""

    url: str
    content_type: str
    charset: str
    body: bytes
    # The answer was longer than the limit: the body is its beginning.
    cut: bool


def is_public(address: str) -> bool:
    """Say whether an IP address is one of the public internet."""
    found = ipaddress.ip_address(address.partition("%")[0])
    if isinstance(found, ipaddress.IPv6Address):
        inner = found.ipv4_mapped or found.sixtofour
        if inner is None and found in NAT64:
            inner = ipaddress.IPv4Address(int(found) & 0xFFFFFFFF)
        if inner is not None:
            found = inner
    return found.is_global and not found.is_multicast


def host_problem(host: str) -> str | None:
    """Return why a host is not one of the public internet, as far as its name tells."""
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return "a name of this machine or this network"
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        return None
    return None if is_public(str(literal)) else "a private or loopback address"


def url_problem(url: str) -> str | None:
    """Return why an address may not stand in a course, without any look-up; None when it may."""
    if any(mark.isspace() or not mark.isprintable() for mark in url):
        return "it holds a space or a control character"
    try:
        parts = urllib.parse.urlsplit(url)
        host, _ = parts.hostname, parts.port
    except ValueError as error:
        return f"not an address ({error})"
    wrong = None
    if parts.scheme not in SCHEMES:
        wrong = "only http and https"
    elif not host:
        wrong = "it names no host"
    elif parts.username is not None or parts.password is not None:
        wrong = "it holds a user name or a password"
    return wrong or host_problem(host or "")


def addresses(host: str, port: int) -> list[str]:
    """Return the addresses of a name."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as error:
        message = f"the name does not resolve ({error})"
        raise FetchError(message) from error
    return list(dict.fromkeys(str(item[4][0]) for item in found))


def checked_address(host: str, port: int) -> str:
    """Return the address to connect to; refuse a name with any address that is not public."""
    found = addresses(host, port)
    private = [address for address in found if not is_public(address)]
    if private or not found:
        message = f"refused: {host} is a private or loopback address"
        raise FetchError(message)
    return found[0]


@final
class Pinned(http.client.HTTPConnection):
    """A connection to one checked address, that asks for the host by its name."""

    def __init__(self, host: str, port: int, address: str) -> None:
        """Remember the address."""
        super().__init__(host, port, timeout=CONNECT_SECONDS)
        self.address: str = address

    @override
    def connect(self) -> None:
        self.sock = socket.create_connection((self.address, self.port), CONNECT_SECONDS)


@final
class PinnedTls(http.client.HTTPSConnection):
    """The same with TLS; the certificate must be of the name."""

    def __init__(self, host: str, port: int, address: str) -> None:
        """Remember the address."""
        self.tls: ssl.SSLContext = ssl.create_default_context()
        super().__init__(host, port, timeout=CONNECT_SECONDS, context=self.tls)
        self.address: str = address

    @override
    def connect(self) -> None:
        plain = socket.create_connection((self.address, self.port), CONNECT_SECONDS)
        self.sock = self.tls.wrap_socket(plain, server_hostname=self.host)


def cut_off(line: socket.socket) -> None:
    """Close a connection that took too long."""
    with contextlib.suppress(OSError):
        line.shutdown(socket.SHUT_RDWR)


def answer_of(
    url: str, connection: http.client.HTTPConnection, deadline: float
) -> tuple[Page | None, str]:
    """Ask for a page; return it, or ("", the address it redirects to)."""
    parts = urllib.parse.urlsplit(url)
    target = urllib.parse.quote(parts.path or "/", safe=SAFE)
    if parts.query:
        target += "?" + urllib.parse.quote(parts.query, safe=SAFE)
    connection.connect()
    # A server that sends a byte now and then resets every timeout of the socket: cut it off.
    watch = threading.Timer(max(deadline - time.monotonic(), 0.1), cut_off, [connection.sock])
    watch.start()
    try:
        connection.request(
            "GET", target, headers={"User-Agent": "course-tool", "Accept-Encoding": "identity"}
        )
        answer = connection.getresponse()
        location = answer.getheader("Location")
        if answer.status in REDIRECTS and location:
            return None, urllib.parse.urljoin(url, location)
        if answer.status >= BAD_STATUS:
            message = f"HTTP {answer.status}"
            raise FetchError(message)
        if answer.getheader("Content-Encoding", "identity").lower() != "identity":
            message = "the answer is compressed, though it was asked not to be"
            raise FetchError(message)
        body = bytearray()
        while len(body) <= MOST_BYTES:
            piece = answer.read1(65536)
            if time.monotonic() > deadline:
                message = "too slow"
                raise FetchError(message)
            if not piece:
                break
            body += piece
        headers = answer.headers
        return Page(
            url,
            headers.get_content_type(),
            headers.get_content_charset() or "utf-8",
            bytes(body[:MOST_BYTES]),
            len(body) > MOST_BYTES,
        ), ""
    finally:
        watch.cancel()


def fetch_page(url: str) -> Page:
    """Read a page, following redirects; FetchError says why not."""
    deadline = time.monotonic() + MOST_SECONDS
    for _ in range(MOST_REDIRECTS + 1):
        problem = url_problem(url)
        if problem:
            message = f"refused: {problem}: {url!r}"
            raise FetchError(message)
        parts = urllib.parse.urlsplit(url)
        port = parts.port or SCHEMES[parts.scheme]
        try:
            host = (parts.hostname or "").encode("idna").decode("ascii")
            address = checked_address(host, port)
            kind = PinnedTls if parts.scheme == "https" else Pinned
            connection = kind(host, port, address)
            try:
                page, url = answer_of(url, connection, deadline)
            finally:
                connection.close()
        except http.client.HTTPException as error:
            # Its text may quote the server: only the kind is told.
            message = f"not an HTTP answer ({type(error).__name__})"
            raise FetchError(message) from error
        except (OSError, UnicodeError) as error:
            message = f"{type(error).__name__}: {error}"
            raise FetchError(message) from error
        if page is not None:
            return page
    message = "too many redirects"
    raise FetchError(message)
