"""Safe outbound HTTP: SSRF guard, checked redirects and a size cap.

Known limit: the host is resolved once for the check and again by httpx when it
connects, so DNS rebinding is not fully covered. In production, also block private
ranges at the network layer (egress proxy or firewall).
"""

import ipaddress
import socket
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

USER_AGENT = "MissionControlAudit/0.1"
MAX_BYTES = 3_000_000
MAX_REDIRECTS = 5


class UnsafeURLError(ValueError):
    """The URL must not be fetched."""


@dataclass
class Page:
    url: str  # after redirects
    status: int
    headers: httpx.Headers
    text: str
    size_bytes: int
    elapsed_ms: int
    truncated: bool


def check_url(url: str) -> str:
    """Allow only http(s) URLs whose every resolved address is public."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeURLError(f"only http and https are allowed, got '{parts.scheme}'")
    if not parts.hostname or parts.username or parts.password:
        raise UnsafeURLError("URL needs a host and must not contain credentials")
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or 443, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError, ValueError) as exc:
        raise UnsafeURLError(f"cannot resolve host '{parts.hostname}'") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        # is_global is False for private, loopback, link-local and reserved ranges.
        if not ip.is_global or ip.is_multicast:
            raise UnsafeURLError(f"'{parts.hostname}' resolves to a non-public address ({ip})")
    return url


def safe_get(url: str, timeout: float = 15.0) -> Page:
    """GET a public URL, re-checking every redirect hop before following it."""
    started = time.perf_counter()
    with httpx.Client(
        timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=False
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            check_url(url)
            with client.stream("GET", url) as response:
                if response.is_redirect and "location" in response.headers:
                    url = urljoin(url, response.headers["location"])
                    continue
                body = bytearray()
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        break
                return Page(
                    url=url,
                    status=response.status_code,
                    headers=response.headers,
                    text=bytes(body).decode(response.charset_encoding or "utf-8", errors="replace"),
                    size_bytes=len(body),
                    elapsed_ms=round((time.perf_counter() - started) * 1000),
                    truncated=len(body) > MAX_BYTES,
                )
    raise UnsafeURLError("too many redirects")
