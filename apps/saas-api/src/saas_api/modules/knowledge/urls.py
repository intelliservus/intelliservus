from __future__ import annotations

import asyncio
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
from psycopg_pool import AsyncConnectionPool

from ...common.logging import JsonLogger
from ..outbound import (
    OutboundBlocked,
    OutboundRequest,
    OutboundTimeout,
    RestrictedHttpConnector,
)

MAX_REDIRECTS = 5
USER_AGENT = "intelliservus-knowledge-ingest/1.0"


class UrlFetchError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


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
    pool: AsyncConnectionPool | None = None,
    logger: JsonLogger | None = None,
    tenant_id: str = "",
    workspace_id: str = "",
) -> FetchedUrl:
    """知识抓取：robots 逻辑保留在本模块，实际请求经统一出站组件（tenant 档）。"""
    connector = RestrictedHttpConnector(
        pool,
        logger or JsonLogger("knowledge-ingest", None),
        resolver=_resolve,
        transport=transport,
    )
    if robots_check and not await _robots_allows(connector, url, timeout_seconds):
        raise UrlFetchError("robots_disallowed", "robots.txt disallows fetching")
    try:
        response = await connector.send(
            OutboundRequest(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                method="GET",
                url=url,
                headers={"User-Agent": USER_AGENT},
                timeout_ms=timeout_seconds * 1000,
                max_bytes=max_bytes,
                max_redirects=MAX_REDIRECTS,
                module="knowledge",
            )
        )
    except OutboundTimeout as exc:
        raise UrlFetchError("timeout", "fetch timed out") from exc
    except OutboundBlocked as exc:
        raise UrlFetchError(_map_blocked(exc), exc.message) from exc
    if response.status_code >= 400:
        raise UrlFetchError("http_error", f"upstream returned {response.status_code}")
    return FetchedUrl(
        url=response.final_url,
        final_ip=response.resolved_ips[0] if response.resolved_ips else "",
        status_code=response.status_code,
        body=response.body,
    )


def _map_blocked(exc: OutboundBlocked) -> str:
    message = exc.message
    if exc.code == "OUTBOUND_SIZE_EXCEEDED":
        return "response_too_large"
    if exc.code == "RATE_LIMITED":
        return "rate_limited"
    if "http/https" in message:
        return "bad_scheme"
    if "port" in message:
        return "bad_port"
    if "private address" in message:
        return "private_address"
    if "resolve" in message:
        return "dns_error"
    if "redirect" in message:
        return "too_many_redirects"
    if "host" in message or "name" in message:
        return "bad_url"
    return "transport_error"


async def _resolve(host: str, port: int) -> list[str]:
    def _run() -> list[str]:
        infos = socket.getaddrinfo(host, port)
        return [str(info[4][0]) for info in infos]

    return await asyncio.to_thread(_run)


async def _robots_allows(
    connector: RestrictedHttpConnector, url: str, timeout_seconds: int
) -> bool:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        response = await connector.send(
            OutboundRequest(
                tenant_id="",
                workspace_id="",
                method="GET",
                url=robots_url,
                headers={"User-Agent": USER_AGENT},
                timeout_ms=timeout_seconds * 1000,
                max_bytes=64 * 1024,
                module="knowledge",
            )
        )
    except OutboundBlocked:
        return True
    if response.status_code >= 400:
        return True
    parser = _Robots(response.body.decode("utf-8", errors="ignore"))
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
