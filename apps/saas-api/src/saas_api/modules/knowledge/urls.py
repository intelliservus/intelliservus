from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443}
MAX_REDIRECTS = 5
USER_AGENT = "intelliservus-knowledge-ingest/1.0"


class UrlFetchError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class _RawResponse:
    status_code: int
    headers: httpx.Headers
    content: bytes


@dataclass(frozen=True)
class FetchedUrl:
    url: str
    final_ip: str
    status_code: int
    body: bytes


async def fetch_url(
    url: str,
    *,
    max_bytes: int,
    timeout_seconds: int,
    robots_check: bool,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FetchedUrl:
    """§8.5 的最小 SSRF 守卫；0013 会替换为统一出站层。"""
    current = url
    async with httpx.AsyncClient(
        timeout=timeout_seconds, follow_redirects=False, transport=transport
    ) as client:
        if robots_check and not await _robots_allows(client, current, timeout_seconds):
            raise UrlFetchError("robots_disallowed", "robots.txt disallows fetching")
        for _ in range(MAX_REDIRECTS + 1):
            _, ip = _validate_target(current)
            response = await _request(client, current, max_bytes)
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    raise UrlFetchError("bad_redirect", "redirect without location")
                current = str(httpx.URL(current).join(location))
                continue
            if response.status_code >= 400:
                raise UrlFetchError("http_error", f"upstream returned {response.status_code}")
            return FetchedUrl(
                url=current, final_ip=ip, status_code=response.status_code, body=response.content
            )
    raise UrlFetchError("too_many_redirects", "redirect limit exceeded")


async def _request(
    client: httpx.AsyncClient, url: str, max_bytes: int
) -> _RawResponse:
    chunks: list[bytes] = []
    total = 0
    try:
        async with client.stream(
            "GET", url, headers={"User-Agent": USER_AGENT}
        ) as response:
            if response.status_code < 400 and response.status_code not in {
                301,
                302,
                303,
                307,
                308,
            }:
                # aiter_bytes 已按 Content-Encoding 解码，不能再用同一响应头重建响应。
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise UrlFetchError("response_too_large", "response exceeds limit")
                    chunks.append(chunk)
            return _RawResponse(
                status_code=response.status_code,
                headers=response.headers,
                content=b"".join(chunks),
            )
    except httpx.TimeoutException as exc:
        raise UrlFetchError("timeout", "fetch timed out") from exc
    except httpx.HTTPError as exc:
        raise UrlFetchError("transport_error", "fetch failed") from exc


def _validate_target(url: str) -> tuple[str, str]:
    parsed = urlparse(url)
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise UrlFetchError("bad_scheme", "only http/https are allowed")
    if parsed.port not in ALLOWED_PORTS:
        raise UrlFetchError("bad_port", "only ports 80/443 are allowed")
    host = parsed.hostname
    if not host:
        raise UrlFetchError("bad_url", "missing host")
    try:
        addresses = {str(info[4][0]) for info in socket.getaddrinfo(host, parsed.port or 80)}
    except socket.gaierror as exc:
        raise UrlFetchError("dns_error", "cannot resolve host") from exc
    for address in addresses:
        if not _is_public(address):
            raise UrlFetchError("private_address", "target resolves to a private address")
    return host, sorted(addresses)[0]


def _is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


async def _robots_allows(
    client: httpx.AsyncClient, url: str, timeout_seconds: int
) -> bool:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        _validate_target(robots_url)
        response = await client.get(
            robots_url, headers={"User-Agent": USER_AGENT}, timeout=timeout_seconds
        )
    except (httpx.HTTPError, UrlFetchError):
        return True
    if response.status_code >= 400:
        return True
    parser = _Robots(response.text)
    return parser.can_fetch(USER_AGENT, url)


class _Robots:
    def __init__(self, text: str) -> None:
        self._rules: list[tuple[str, bool]] = []
        for line in text.splitlines():
            lowered = line.strip().lower()
            if ":" not in lowered:
                continue
            key, value = lowered.split(":", 1)
            if key.strip() == "disallow" and value.strip():
                self._rules.append((value.strip(), False))
            elif key.strip() == "allow" and value.strip():
                self._rules.append((value.strip(), True))

    def can_fetch(self, _agent: str, url: str) -> bool:
        path = urlparse(url).path or "/"
        best: tuple[int, bool] | None = None
        for rule, allowed in self._rules:
            if path.startswith(rule) and (best is None or len(rule) > best[0]):
                best = (len(rule), allowed)
        return True if best is None else best[1]
