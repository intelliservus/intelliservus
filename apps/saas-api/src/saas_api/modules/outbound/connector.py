from __future__ import annotations

import asyncio
import socket
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx
from psycopg_pool import AsyncConnectionPool

from ...common.logging import JsonLogger
from .addresses import (
    ResolvedTarget,
    Resolver,
    mask_url,
    normalize_host,
    pin_url,
    resolve_target,
)
from .audit import OutboundAuditWriter
from .gateway import (
    OutboundBlocked,
    OutboundLimited,
    OutboundRequest,
    OutboundResponse,
    OutboundTimeout,
    Profile,
)
from .limits import OutboundLimiter


@dataclass(frozen=True)
class _RawResponse:
    status_code: int
    headers: httpx.Headers
    body: bytes


class RestrictedHttpConnector:
    """统一出站连接器：校验与连接在同一调用栈完成，连接绑定已校验 IP。"""

    def __init__(
        self,
        pool: AsyncConnectionPool | None,
        logger: JsonLogger,
        *,
        resolver: Resolver | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        limiter: OutboundLimiter | None = None,
        audit: OutboundAuditWriter | None = None,
        concurrency: int = 8,
        qps: int = 20,
        burst: int = 20,
    ) -> None:
        self._resolver = resolver or _system_resolver
        self._transport = transport
        self._limiter = limiter or OutboundLimiter(
            concurrency=concurrency, qps=qps, burst=burst
        )
        self._audit = audit or OutboundAuditWriter(pool, logger)
        self._logger = logger

    async def validate_target(
        self, url: str, *, profile: Profile = "tenant"
    ) -> tuple[str, ...]:
        target = await resolve_target(url, profile=profile, resolver=self._resolver)
        return target.ips

    async def send(self, request: OutboundRequest) -> OutboundResponse:
        started = time.perf_counter()
        current = request.url
        method = request.method.upper()
        body = request.body
        chain: list[str] = []
        resolved: tuple[str, ...] = ()
        limit_host = _best_effort_host(request.url)
        try:
            async with self._limiter.slot(request.tenant_id, limit_host):
                for _ in range(request.max_redirects + 1):
                    target = await resolve_target(
                        current, profile=request.profile, resolver=self._resolver
                    )
                    resolved = target.ips
                    response = await self._send_once(
                        request, current, method, body, target
                    )
                    chain.append(mask_url(current))
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            raise OutboundBlocked(
                                "OUTBOUND_BLOCKED", "redirect without location"
                            )
                        next_url = urljoin(current, location)
                        if urlsplit(next_url).scheme != urlsplit(current).scheme:
                            raise OutboundBlocked(
                                "OUTBOUND_BLOCKED", "cross-scheme redirect is not allowed"
                            )
                        if response.status_code == 303 or (
                            response.status_code in {301, 302}
                            and method not in {"GET", "HEAD"}
                        ):
                            method, body = "GET", None
                        current = next_url
                        continue

                    await self._audit.record(
                        request,
                        decision="allowed",
                        url=current,
                        host=target.host,
                        ips=target.ips,
                        chain=chain,
                        status=response.status_code,
                        latency_ms=_elapsed_ms(started),
                    )
                    return OutboundResponse(
                        status_code=response.status_code,
                        headers=dict(response.headers),
                        body=response.body,
                        final_url=current,
                        resolved_ips=target.ips,
                        redirect_chain=tuple(chain),
                    )
                raise OutboundBlocked("OUTBOUND_BLOCKED", "redirect limit exceeded")
        except OutboundBlocked as exc:
            await self._audit.record(
                request,
                decision="blocked",
                url=current,
                host=_best_effort_host(current),
                ips=resolved,
                chain=chain,
                status=None,
                latency_ms=_elapsed_ms(started),
                reason=exc.code,
            )
            raise

    async def _send_once(
        self,
        request: OutboundRequest,
        url: str,
        method: str,
        body: bytes | None,
        target: ResolvedTarget,
    ) -> _RawResponse:
        headers = {
            key: value
            for key, value in request.headers.items()
            if key.lower() not in {"host", "content-length"}
        }
        default_port = 443 if urlsplit(url).scheme == "https" else 80
        headers["Host"] = (
            target.host if target.port == default_port else f"{target.host}:{target.port}"
        )
        pinned = pin_url(url, target.ip)
        timeout = httpx.Timeout(max(request.timeout_ms / 1000, 0.1))
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=False,
                transport=self._transport,
                trust_env=False,
            ) as client:
                built = client.build_request(
                    method,
                    pinned,
                    headers=headers,
                    content=body,
                    extensions={"sni_hostname": target.host},
                )
                response = await client.send(built, stream=True)
                try:
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > request.max_bytes:
                            raise OutboundBlocked(
                                "OUTBOUND_SIZE_EXCEEDED", "response exceeds size limit"
                            )
                        chunks.append(chunk)
                    return _RawResponse(
                        status_code=response.status_code,
                        headers=response.headers,
                        body=b"".join(chunks),
                    )
                finally:
                    await response.aclose()
        except httpx.TimeoutException as exc:
            raise OutboundTimeout() from exc
        except httpx.HTTPError as exc:
            raise OutboundBlocked("OUTBOUND_BLOCKED", "outbound request failed") from exc


async def _system_resolver(host: str, port: int) -> list[str]:
    def _resolve() -> list[str]:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        return [str(info[4][0]) for info in infos]

    return await asyncio.to_thread(_resolve)


def _best_effort_host(url: str) -> str:
    try:
        raw = urlsplit(url).hostname
        return "" if raw is None else normalize_host(raw)
    except OutboundBlocked:
        return ""


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


__all__ = ["OutboundLimited", "RestrictedHttpConnector"]
