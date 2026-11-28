from __future__ import annotations

from typing import Any

import httpx
import pytest

from saas_api.modules.knowledge import urls
from saas_api.modules.knowledge.urls import UrlFetchError, fetch_url

PUBLIC_IP = "93.184.216.34"


def fake_dns(monkeypatch: pytest.MonkeyPatch, address: str = PUBLIC_IP) -> None:
    def resolver(host: str, port: int) -> list[tuple[Any, ...]]:
        return [(2, 1, 6, "", (address, port))]

    monkeypatch.setattr(urls.socket, "getaddrinfo", resolver)


async def fetch(handler: Any, url: str, **overrides: Any) -> Any:
    options = {
        "max_bytes": 1024,
        "timeout_seconds": 5,
        "robots_check": False,
        "transport": httpx.MockTransport(handler),
    }
    options.update(overrides)
    return await fetch_url(url, **options)


async def test_fetches_public_url(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_dns(monkeypatch)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>ok</html>")

    result = await fetch(handler, "https://example.com/page")

    assert result.body == b"<html>ok</html>"
    assert result.final_ip == PUBLIC_IP


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("ftp://example.com/a", "bad_scheme"),
        ("http://example.com:22/a", "bad_port"),
    ],
)
async def test_scheme_and_port_are_restricted(
    monkeypatch: pytest.MonkeyPatch, url: str, code: str
) -> None:
    fake_dns(monkeypatch)

    with pytest.raises(UrlFetchError) as exc:
        await fetch(lambda request: httpx.Response(200), url)
    assert exc.value.code == code


async def test_private_address_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_dns(monkeypatch, "127.0.0.1")

    with pytest.raises(UrlFetchError) as exc:
        await fetch(lambda request: httpx.Response(200), "http://localhost/a")
    assert exc.value.code == "private_address"


async def test_redirect_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_dns(monkeypatch)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "/next"})

    with pytest.raises(UrlFetchError) as exc:
        await fetch(handler, "http://example.com/a")
    assert exc.value.code == "too_many_redirects"


async def test_response_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_dns(monkeypatch)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 4096)

    with pytest.raises(UrlFetchError) as exc:
        await fetch(handler, "http://example.com/a", max_bytes=1024)
    assert exc.value.code == "response_too_large"


async def test_timeout_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_dns(monkeypatch)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("slow")

    with pytest.raises(UrlFetchError) as exc:
        await fetch(handler, "http://example.com/a")
    assert exc.value.code == "timeout"


async def test_robots_disallow_blocks_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_dns(monkeypatch)
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private")
        return httpx.Response(200, content=b"should not fetch")

    with pytest.raises(UrlFetchError) as exc:
        await fetch(handler, "http://example.com/private/a", robots_check=True)
    assert exc.value.code == "robots_disallowed"
    assert calls == ["/robots.txt"]


async def test_gzip_response_is_decompressed_once(monkeypatch: pytest.MonkeyPatch) -> None:
    import gzip

    fake_dns(monkeypatch)
    body = gzip.compress(b"<html>compressed</html>")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=body, headers={"content-encoding": "gzip"}
        )

    result = await fetch(handler, "http://example.com/a")

    assert result.body == b"<html>compressed</html>"
