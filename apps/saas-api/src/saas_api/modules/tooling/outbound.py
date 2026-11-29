from __future__ import annotations

import asyncio
import ipaddress
import socket
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

import httpx
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from ...common.logging import JsonLogger
from ...database.transaction import tenant_context

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443}
MAX_REDIRECTS = 5
MODULE = "tooling"

METADATA_ADDRESSES = {
    "169.254.169.254",
    "169.254.170.2",
    "100.100.100.200",
    "fd00:ec2::254",
}
SHARED_ADDRESS_SPACE = ipaddress.ip_network("100.64.0.0/10")

RemoteResolver = Callable[[str, int], Awaitable[list[str]]]


class OutboundBlocked(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class OutboundTimeout(OutboundBlocked):
    def __init__(self, message: str = "outbound request timed out") -> None:
        super().__init__("TOOL_TIMEOUT_UNKNOWN", message)


@dataclass(frozen=True)
class _RawResponse:
    status_code: int
    headers: httpx.Headers
    body: bytes


@dataclass(frozen=True)
class OutboundRequest:
    tenant_id: str
    workspace_id: str
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes | None = None
    timeout_ms: int = 15000
    max_bytes: int = 5 * 1024 * 1024
    agent_run_id: str | None = None
    execution_id: str | None = None
    module: str = MODULE


@dataclass(frozen=True)
class OutboundResponse:
    status_code: int
    headers: dict[str, str]
    body: bytes
    final_url: str
    resolved_ips: tuple[str, ...]
    redirect_chain: tuple[str, ...]


class OutboundGateway:
    """出站端口。0013 会用统一连接器替换，契约保持不变。"""

    async def send(self, request: OutboundRequest) -> OutboundResponse:  # pragma: no cover
        raise NotImplementedError

    async def validate_target(self, url: str) -> tuple[str, ...]:  # pragma: no cover
        raise NotImplementedError


class RestrictedHttpConnector(OutboundGateway):
    """§9.5 的过渡实现：校验与连接绑定在同一函数内，连接使用已校验 IP。"""

    def __init__(
        self,
        pool: AsyncConnectionPool | None,
        logger: JsonLogger,
        *,
        resolver: RemoteResolver | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._pool = pool
        self._logger = logger
        self._resolver = resolver or _system_resolver
        self._transport = transport

    async def validate_target(self, url: str) -> tuple[str, ...]:
        _, _, ips, _ = await self._resolve(url)
        return ips

    async def send(self, request: OutboundRequest) -> OutboundResponse:
        started = time.perf_counter()
        current = request.url
        method = request.method.upper()
        body = request.body
        chain: list[str] = []
        resolved: tuple[str, ...] = ()
        try:
            for _ in range(MAX_REDIRECTS + 1):
                host, port, ips, ip = await self._resolve(current)
                resolved = ips
                response = await self._send_once(
                    request, current, method, body, host, port, ip
                )
                chain.append(_mask_url(current))
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise OutboundBlocked("OUTBOUND_BLOCKED", "redirect without location")
                    target = urljoin(current, location)
                    if urlsplit(target).scheme != urlsplit(current).scheme:
                        raise OutboundBlocked(
                            "OUTBOUND_BLOCKED", "cross-scheme redirect is not allowed"
                        )
                    if response.status_code == 303 or (
                        response.status_code in {301, 302} and method not in {"GET", "HEAD"}
                    ):
                        method, body = "GET", None
                    current = target
                    continue

                await self._audit(
                    request,
                    decision="allowed",
                    url=current,
                    ips=ips,
                    chain=chain,
                    status=response.status_code,
                    latency_ms=_elapsed_ms(started),
                )
                return OutboundResponse(
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    body=response.body,
                    final_url=current,
                    resolved_ips=ips,
                    redirect_chain=tuple(chain),
                )
            raise OutboundBlocked("OUTBOUND_BLOCKED", "redirect limit exceeded")
        except OutboundBlocked as exc:
            await self._audit(
                request,
                decision="blocked",
                url=current,
                ips=resolved,
                chain=chain,
                status=None,
                latency_ms=_elapsed_ms(started),
                reason=exc.code,
            )
            raise

    # --- 内部 -----------------------------------------------------------------

    async def _resolve(self, url: str) -> tuple[str, int, tuple[str, ...], str]:
        parsed = urlsplit(url)
        if parsed.scheme not in ALLOWED_SCHEMES:
            raise OutboundBlocked("OUTBOUND_BLOCKED", "only http/https are allowed")
        if parsed.port not in ALLOWED_PORTS:
            raise OutboundBlocked("OUTBOUND_BLOCKED", "port is not allowed")
        if parsed.username or parsed.password:
            raise OutboundBlocked("OUTBOUND_BLOCKED", "userinfo is not allowed")
        host = parsed.hostname
        if not host:
            raise OutboundBlocked("OUTBOUND_BLOCKED", "missing host")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        addresses = _dedupe(await self._resolver(host, port))
        if not addresses:
            raise OutboundBlocked("OUTBOUND_BLOCKED", "host did not resolve")

        blocked = [address for address in addresses if not _is_public(address)]
        if blocked:
            # 混合公网/内网解析结果视为重绑定或投毒尝试，与纯内网目标区分审计。
            if len(blocked) != len(addresses):
                raise OutboundBlocked(
                    "OUTBOUND_DNS_REBIND_DETECTED", "host resolves to mixed address ranges"
                )
            raise OutboundBlocked("OUTBOUND_BLOCKED", "host resolves to a private address")
        return host, port, tuple(addresses), addresses[0]

    async def _send_once(
        self,
        request: OutboundRequest,
        url: str,
        method: str,
        body: bytes | None,
        host: str,
        port: int,
        ip: str,
    ) -> _RawResponse:
        headers = {
            key: value
            for key, value in request.headers.items()
            if key.lower() not in {"host", "content-length"}
        }
        default_port = 443 if urlsplit(url).scheme == "https" else 80
        headers["Host"] = host if port == default_port else f"{host}:{port}"
        pinned = _pin_url(url, ip)
        timeout = httpx.Timeout(max(request.timeout_ms / 1000, 0.1))
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                built = client.build_request(
                    method,
                    pinned,
                    headers=headers,
                    content=body,
                    extensions={"sni_hostname": host},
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

    async def _audit(
        self,
        request: OutboundRequest,
        *,
        decision: str,
        url: str,
        ips: tuple[str, ...],
        chain: list[str],
        status: int | None,
        latency_ms: int,
        reason: str | None = None,
    ) -> None:
        if self._pool is None:
            return
        try:
            async with tenant_context(self._pool, request.tenant_id) as conn:
                await conn.execute(
                    """
                    INSERT INTO audit.outbound_request_audits
                      (tenant_id, workspace_id, agent_run_id, execution_id, module,
                       url_masked, resolved_ips, redirect_chain, decision, status,
                       latency_ms, block_reason)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    [
                        request.tenant_id,
                        request.workspace_id,
                        request.agent_run_id,
                        request.execution_id,
                        request.module,
                        _mask_url(url),
                        list(ips),
                        Jsonb(chain),
                        decision,
                        None if status is None else str(status),
                        latency_ms,
                        reason,
                    ],
                )
        except Exception as exc:  # 审计写失败不能吞掉原始判定
            self._logger.warn("OUTBOUND_AUDIT_FAILED", str(exc), decision=decision)


async def _system_resolver(host: str, port: int) -> list[str]:
    def _resolve() -> list[str]:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        return [str(info[4][0]) for info in infos]

    return await asyncio.to_thread(_resolve)


def is_public_address(address: str) -> bool:
    return _is_public(address)


def _dedupe(addresses: list[str]) -> list[str]:
    seen: list[str] = []
    for address in addresses:
        if address not in seen:
            seen.append(address)
    return seen


def _is_public(address: str) -> bool:
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped is not None:
        parsed = parsed.ipv4_mapped
    if str(parsed) in METADATA_ADDRESSES:
        return False
    if parsed.version == 4 and parsed in SHARED_ADDRESS_SPACE:
        return False
    return not (
        parsed.is_private
        or parsed.is_loopback
        or parsed.is_link_local
        or parsed.is_multicast
        or parsed.is_reserved
        or parsed.is_unspecified
    )


def _pin_url(url: str, ip: str) -> str:
    parsed = urlsplit(url)
    host = f"[{ip}]" if ":" in ip else ip
    port = parsed.port
    default_port = 443 if parsed.scheme == "https" else 80
    netloc = host if port in (None, default_port) else f"{host}:{port}"
    return urlunsplit((parsed.scheme, netloc, parsed.path or "/", parsed.query, ""))


def _mask_url(url: str) -> str:
    parsed = urlsplit(url)
    query = "&".join(f"{key}=***" for key, _ in parse_qsl(parsed.query, keep_blank_values=True))
    netloc = parsed.netloc
    if "@" in netloc:
        netloc = netloc.rsplit("@", 1)[1]
    return urlunsplit((parsed.scheme, netloc, parsed.path, query, ""))


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
