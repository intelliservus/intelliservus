from __future__ import annotations

import ipaddress
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from .gateway import OutboundBlocked, Profile

ALLOWED_SCHEMES = {"http", "https"}
TENANT_PORTS = {None, 80, 443}
DEFAULT_MAX_REDIRECTS = 5

METADATA_ADDRESSES = {
    "169.254.169.254",
    "169.254.170.2",
    "100.100.100.200",
    "fd00:ec2::254",
}
SHARED_ADDRESS_SPACE = ipaddress.ip_network("100.64.0.0/10")

Resolver = Callable[[str, int], Awaitable[list[str]]]


@dataclass(frozen=True)
class ResolvedTarget:
    scheme: str
    host: str
    port: int
    ip: str
    ips: tuple[str, ...]


async def resolve_target(
    url: str, *, profile: Profile, resolver: Resolver
) -> ResolvedTarget:
    scheme, host, port = normalize_url(url, profile=profile)
    addresses = _dedupe(await resolver(host, port))
    if not addresses:
        raise OutboundBlocked("OUTBOUND_BLOCKED", "host did not resolve")

    if profile == "tenant":
        blocked = [address for address in addresses if not is_public_address(address)]
        if blocked:
            # 混合公网/内网解析结果视为重绑定或投毒尝试，与纯内网目标区分审计。
            if len(blocked) != len(addresses):
                raise OutboundBlocked(
                    "OUTBOUND_DNS_REBIND_DETECTED", "host resolves to mixed address ranges"
                )
            raise OutboundBlocked("OUTBOUND_BLOCKED", "host resolves to a private address")
        usable: tuple[str, ...] = addresses
    else:
        usable = tuple(
            address for address in addresses if is_platform_address(address)
        )
        if not usable:
            raise OutboundBlocked("OUTBOUND_BLOCKED", "host resolves to a blocked address")
    return ResolvedTarget(
        scheme=scheme,
        host=host,
        port=port,
        ip=usable[0],
        ips=tuple(addresses),
    )


def normalize_url(url: str, *, profile: Profile) -> tuple[str, str, int]:
    parsed = urlsplit(url)
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise OutboundBlocked("OUTBOUND_BLOCKED", "only http/https are allowed")
    if parsed.username or parsed.password:
        raise OutboundBlocked("OUTBOUND_BLOCKED", "userinfo is not allowed")
    if parsed.fragment:
        raise OutboundBlocked("OUTBOUND_BLOCKED", "fragment is not allowed")
    if profile == "tenant" and parsed.port not in TENANT_PORTS:
        raise OutboundBlocked("OUTBOUND_BLOCKED", "port is not allowed")
    if profile == "platform" and parsed.port is not None and not 1 <= parsed.port <= 65535:
        raise OutboundBlocked("OUTBOUND_BLOCKED", "port is not allowed")
    raw_host = parsed.hostname
    if not raw_host:
        raise OutboundBlocked("OUTBOUND_BLOCKED", "missing host")
    host = normalize_host(raw_host)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    return parsed.scheme, host, port


def normalize_host(raw_host: str) -> str:
    if "%" in raw_host:
        raise OutboundBlocked("OUTBOUND_BLOCKED", "zone id is not allowed")
    if any(char.isspace() or ord(char) < 0x20 for char in raw_host):
        raise OutboundBlocked("OUTBOUND_BLOCKED", "host contains control characters")
    if "\\" in raw_host:
        raise OutboundBlocked("OUTBOUND_BLOCKED", "host contains invalid characters")
    try:
        ipaddress.ip_address(raw_host)
        return raw_host.lower()
    except ValueError:
        pass
    try:
        host = raw_host.encode("idna").decode("ascii").lower().rstrip(".")
    except UnicodeError as exc:
        raise OutboundBlocked("OUTBOUND_BLOCKED", "host is not a valid name") from exc
    if not host or any(label == "" for label in host.split(".")):
        raise OutboundBlocked("OUTBOUND_BLOCKED", "host is not a valid name")
    return host


def is_public_address(address: str) -> bool:
    parsed = _parse_address(address)
    if parsed is None:
        return False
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


def is_platform_address(address: str) -> bool:
    """平台静态配置端点允许私网/回环，但仍拒绝元数据、链路本地与保留地址。"""
    parsed = _parse_address(address)
    if parsed is None:
        return False
    if str(parsed) in METADATA_ADDRESSES:
        return False
    if parsed.version == 4 and parsed in SHARED_ADDRESS_SPACE:
        return False
    return not (
        parsed.is_link_local
        or parsed.is_multicast
        or parsed.is_reserved
        or parsed.is_unspecified
    )


def pin_url(url: str, ip: str) -> str:
    parsed = urlsplit(url)
    host = f"[{ip}]" if ":" in ip else ip
    port = parsed.port
    default_port = 443 if parsed.scheme == "https" else 80
    netloc = host if port in (None, default_port) else f"{host}:{port}"
    return urlunsplit((parsed.scheme, netloc, parsed.path or "/", parsed.query, ""))


def mask_url(url: str) -> str:
    parsed = urlsplit(url)
    query = "&".join(
        f"{key}=***" for key, _ in parse_qsl(parsed.query, keep_blank_values=True)
    )
    netloc = parsed.netloc
    if "@" in netloc:
        netloc = netloc.rsplit("@", 1)[1]
    return urlunsplit((parsed.scheme, netloc, parsed.path, query, ""))


def _parse_address(address: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return None
    if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped is not None:
        return parsed.ipv4_mapped
    return parsed


def _dedupe(addresses: list[str]) -> tuple[str, ...]:
    seen: list[str] = []
    for address in addresses:
        if address not in seen:
            seen.append(address)
    return tuple(seen)
