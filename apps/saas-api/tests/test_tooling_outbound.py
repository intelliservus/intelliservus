from __future__ import annotations

import io
import ipaddress
from typing import Any

import httpx
import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.common.logging import JsonLogger
from saas_api.modules.outbound import (
    OutboundBlocked,
    OutboundLimited,
    OutboundRequest,
    OutboundTimeout,
    RestrictedHttpConnector,
)
from saas_api.modules.outbound.addresses import normalize_host, normalize_url
from saas_api.modules.outbound.limits import OutboundLimiter
from support import fetch_all

PUBLIC_IP = "93.184.216.34"


def _request(**overrides: Any) -> OutboundRequest:
    values: dict[str, Any] = {
        "tenant_id": "11111111-1111-1111-1111-111111111111",
        "workspace_id": "22222222-2222-2222-2222-222222222222",
        "method": "GET",
        "url": "https://api.example.com/orders/1?token=secret",
        "headers": {"Authorization": "Bearer value"},
        "timeout_ms": 1000,
        "max_bytes": 1024,
    }
    values.update(overrides)
    return OutboundRequest(**values)


def _connector(
    handler: Any,
    *,
    addresses: list[str] | None = None,
    pool: AsyncConnectionPool | None = None,
    log_stream: io.StringIO | None = None,
) -> RestrictedHttpConnector:
    async def resolver(host: str, _port: int) -> list[str]:
        if addresses is not None:
            return addresses
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return [PUBLIC_IP]
        return [host]

    return RestrictedHttpConnector(
        pool,
        JsonLogger("test", log_stream or io.StringIO()),
        resolver=resolver,
        transport=httpx.MockTransport(handler),
    )


async def test_request_is_pinned_to_validated_ip() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    result = await _connector(handler).send(_request())

    assert result.status_code == 200
    assert result.body == b'{"ok":true}'
    assert seen[0].url.host == PUBLIC_IP
    assert seen[0].headers["host"] == "api.example.com"
    assert seen[0].extensions["sni_hostname"] == "api.example.com"


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "192.168.1.10",
        "169.254.169.254",
        "100.100.100.200",
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "fe80::1",
        "fd00:ec2::254",
        "::ffff:169.254.169.254",
    ],
)
async def test_private_and_metadata_targets_are_blocked(address: str) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not connect")

    with pytest.raises(OutboundBlocked) as error:
        await _connector(handler, addresses=[address]).send(_request())

    assert error.value.code == "OUTBOUND_BLOCKED"


async def test_mixed_resolution_is_treated_as_rebinding() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not connect")

    with pytest.raises(OutboundBlocked) as error:
        await _connector(
            handler, addresses=[PUBLIC_IP, "127.0.0.1"]
        ).send(_request())

    assert error.value.code == "OUTBOUND_DNS_REBIND_DETECTED"


async def test_redirects_are_revalidated_and_limited() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        index = len(seen)
        return httpx.Response(302, headers={"location": f"/hop{index}"})

    with pytest.raises(OutboundBlocked, match="redirect limit"):
        await _connector(handler).send(_request())

    assert len(seen) == 6


async def test_cross_scheme_redirect_is_blocked() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://api.example.com/next"})

    with pytest.raises(OutboundBlocked, match="cross-scheme"):
        await _connector(handler).send(_request())


async def test_response_size_limit() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 64)

    with pytest.raises(OutboundBlocked) as error:
        await _connector(handler).send(_request(max_bytes=16))

    assert error.value.code == "OUTBOUND_SIZE_EXCEEDED"


async def test_timeout_maps_to_unknown_result() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("boom", request=request)

    with pytest.raises(OutboundTimeout) as error:
        await _connector(handler).send(_request())

    assert error.value.code == "TOOL_TIMEOUT_UNKNOWN"


async def test_audit_records_allowed_and_blocked_attempts(
    admin_pool: AsyncConnectionPool, log_stream: io.StringIO, clean_db: None
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"ok")

    connector = _connector(handler, pool=admin_pool, log_stream=log_stream)
    await connector.send(_request())
    with pytest.raises(OutboundBlocked):
        await connector.send(_request(url="http://127.0.0.1/orders"))

    rows = await fetch_all(
        admin_pool,
        """
        SELECT decision, url_masked, block_reason, resolved_ips
          FROM audit.outbound_request_audits ORDER BY id
        """,
    )
    assert [row["decision"] for row in rows] == ["allowed", "blocked"]
    assert rows[0]["url_masked"] == "https://api.example.com/orders/1?token=***"
    assert rows[1]["block_reason"] == "OUTBOUND_BLOCKED"
    assert rows[1]["resolved_ips"] == []


async def test_encoded_ip_forms_are_classified_after_resolution() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not connect")

    async def resolver(host: str, _port: int) -> list[str]:
        assert host == "2130706433"
        return ["127.0.0.1"]

    connector = RestrictedHttpConnector(
        None,
        JsonLogger("test", io.StringIO()),
        resolver=resolver,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(OutboundBlocked) as error:
        await connector.send(_request(url="http://2130706433/orders"))

    assert error.value.code == "OUTBOUND_BLOCKED"


def test_host_normalization_rejects_zone_userinfo_and_idna() -> None:
    with pytest.raises(OutboundBlocked):
        normalize_host("fe80::1%25eth0")
    with pytest.raises(OutboundBlocked):
        normalize_url("http://user:pass@api.example.com/orders", profile="tenant")
    with pytest.raises(OutboundBlocked):
        normalize_url("https://api.example.com/orders#frag", profile="tenant")
    assert normalize_host("例え.com") == "xn--r8jz45g.com"


async def test_platform_profile_allows_private_and_ports() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=b"ok")

    connector = _connector(handler, addresses=["10.0.0.5"])
    result = await connector.send(
        _request(
            url="http://chatwoot.internal:3000/api/v1/accounts",
            profile="platform",
            module="channel_mapping",
        )
    )

    assert result.status_code == 200
    assert seen[0].url.host == "10.0.0.5"
    assert seen[0].headers["host"] == "chatwoot.internal:3000"


async def test_platform_profile_still_blocks_metadata() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not connect")

    with pytest.raises(OutboundBlocked):
        await _connector(handler, addresses=["169.254.169.254"]).send(
            _request(profile="platform")
        )


async def test_limiter_rejects_excess_concurrency_and_rate() -> None:
    limiter = OutboundLimiter(concurrency=1, qps=1, burst=1, acquire_timeout=0.01)
    async with limiter.slot("tenant-1", "api.example.com"):
        with pytest.raises(OutboundLimited):
            async with limiter.slot("tenant-1", "api.example.com"):
                pass

    async with limiter.slot("tenant-2", "api.example.com"):
        pass
    with pytest.raises(OutboundLimited):
        async with limiter.slot("tenant-2", "api.example.com"):
            pass


async def test_audit_records_profile_and_target_host(
    admin_pool: AsyncConnectionPool, log_stream: io.StringIO, clean_db: None
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"ok")

    connector = _connector(handler, pool=admin_pool, log_stream=log_stream)
    await connector.send(
        _request(profile="platform", module="model_gateway", url="http://10.0.0.5:8080/v1")
    )

    row = await fetch_all(
        admin_pool,
        "SELECT profile, target_host, module FROM audit.outbound_request_audits "
        "WHERE module = 'model_gateway'",
    )
    assert row == [
        {"profile": "platform", "target_host": "10.0.0.5", "module": "model_gateway"}
    ]
