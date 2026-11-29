from __future__ import annotations

import io
from typing import Any

import httpx
import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.common.logging import JsonLogger
from saas_api.modules.outbound import (
    OutboundBlocked,
    OutboundRequest,
    RestrictedHttpConnector,
)
from support import fetch_all

PUBLIC_IP = "93.184.216.34"

DNS: dict[str, list[str]] = {
    "api.example.com": [PUBLIC_IP],
    "meta.example.com": ["169.254.169.254"],
    "private.example.com": ["10.1.2.3"],
    "linklocal.example.com": ["169.254.1.1"],
    "v6loop.example.com": ["::1"],
    "mixed.example.com": [PUBLIC_IP, "10.0.0.1"],
    "2130706433": ["127.0.0.1"],
    "0x7f000001": ["127.0.0.1"],
    "017700000001": ["127.0.0.1"],
}


async def resolver(host: str, _port: int) -> list[str]:
    if host in DNS:
        return DNS[host]
    return [host]


def connector(handler: Any, **kwargs: Any) -> RestrictedHttpConnector:
    return RestrictedHttpConnector(
        kwargs.pop("pool", None),
        JsonLogger("test", io.StringIO()),
        resolver=resolver,
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


def request(url: str, **overrides: Any) -> OutboundRequest:
    values: dict[str, Any] = {
        "tenant_id": "11111111-1111-1111-1111-111111111111",
        "workspace_id": "22222222-2222-2222-2222-222222222222",
        "method": "GET",
        "url": url,
        "module": "knowledge",
    }
    values.update(overrides)
    return OutboundRequest(**values)


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("http://private.example.com/a", "OUTBOUND_BLOCKED"),
        ("http://127.0.0.1/a", "OUTBOUND_BLOCKED"),
        ("http://linklocal.example.com/a", "OUTBOUND_BLOCKED"),
        ("http://meta.example.com/latest/meta-data", "OUTBOUND_BLOCKED"),
        ("http://[::1]/a", "OUTBOUND_BLOCKED"),
        ("http://2130706433/a", "OUTBOUND_BLOCKED"),
        ("http://0x7f000001/a", "OUTBOUND_BLOCKED"),
        ("http://017700000001/a", "OUTBOUND_BLOCKED"),
        ("http://mixed.example.com/a", "OUTBOUND_DNS_REBIND_DETECTED"),
    ],
)
async def test_ssrf_targets_are_blocked(url: str, code: str) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, content=b"leaked")

    with pytest.raises(OutboundBlocked) as error:
        await connector(handler).send(request(url))

    assert error.value.code == code
    assert calls == 0


async def test_redirect_to_private_target_is_blocked() -> None:
    calls: list[str] = []

    def handler(inner: httpx.Request) -> httpx.Response:
        calls.append(str(inner.url))
        return httpx.Response(302, headers={"location": "http://private.example.com/x"})

    with pytest.raises(OutboundBlocked) as error:
        await connector(handler).send(request("https://api.example.com/a"))

    assert error.value.code == "OUTBOUND_BLOCKED"
    assert len(calls) == 1


async def test_malformed_hosts_are_rejected_before_dns() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not connect")

    for url in (
        "http://user:pass@api.example.com/a",
        "https://api.example.com/a#frag",
        "http://[fe80::1%25eth0]/a",
    ):
        with pytest.raises(OutboundBlocked):
            await connector(handler).send(request(url))


async def test_blocked_attempts_are_audited(
    admin_pool: AsyncConnectionPool, clean_db: None
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not connect")

    with pytest.raises(OutboundBlocked):
        await connector(handler, pool=admin_pool).send(
            request("http://private.example.com/a")
        )

    rows = await fetch_all(
        admin_pool,
        "SELECT decision, profile, target_host, block_reason "
        "FROM audit.outbound_request_audits",
    )
    assert rows == [
        {
            "decision": "blocked",
            "profile": "tenant",
            "target_host": "private.example.com",
            "block_reason": "OUTBOUND_BLOCKED",
        }
    ]
