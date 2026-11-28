from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from saas_api.modules.agent_runtime.model import (
    AnthropicModelClient,
    ModelRequest,
    ModelUnavailable,
)


def make_client(handler: Any, *, api_key: str = "test-key") -> AnthropicModelClient:
    return AnthropicModelClient(
        base_url="https://model.test",
        api_key=api_key,
        transport=httpx.MockTransport(handler),
    )


REQUEST = ModelRequest(system="sys", prompt="hi", model="claude-test", max_tokens=64)


async def test_complete_returns_text_and_usage() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["api_key"] = request.headers.get("x-api-key")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "claude-test",
                "content": [{"type": "text", "text": "建议回复"}],
                "usage": {"input_tokens": 12, "output_tokens": 7},
            },
        )

    async with make_client(handler) as client:
        result = await client.complete(REQUEST)

    assert result.text == "建议回复"
    assert result.input_tokens == 12
    assert result.output_tokens == 7
    assert seen["path"] == "/v1/messages"
    assert seen["api_key"] == "test-key"
    assert seen["body"]["messages"] == [{"role": "user", "content": "hi"}]


async def test_missing_api_key_does_not_call_network() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("network should not be called")

    async with make_client(handler, api_key="") as client:
        with pytest.raises(ModelUnavailable):
            await client.complete(REQUEST)


@pytest.mark.parametrize(
    "outcome",
    ["status_500", "status_400", "non_json", "no_text", "timeout"],
)
async def test_failures_map_to_model_unavailable(outcome: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if outcome == "timeout":
            raise httpx.TimeoutException("slow")
        if outcome == "non_json":
            return httpx.Response(200, content=b"not-json")
        if outcome == "no_text":
            return httpx.Response(200, json={"content": []})
        return httpx.Response(500 if outcome == "status_500" else 400, json={})

    async with make_client(handler) as client:
        with pytest.raises(ModelUnavailable):
            await client.complete(REQUEST)
