from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from saas_api.modules.knowledge.embedding import (
    BATCH_SIZE,
    EmbeddingUnavailable,
    HashEmbeddingClient,
    HttpEmbeddingClient,
)


def http_client(handler: Any, *, dimensions: int = 4) -> HttpEmbeddingClient:
    return HttpEmbeddingClient(
        base_url="https://embed.test",
        model="bge-m3",
        api_key="key",
        dimensions=dimensions,
        transport=httpx.MockTransport(handler),
    )


async def test_hash_embedding_is_deterministic_and_sized() -> None:
    client = HashEmbeddingClient(dimensions=8)

    first = await client.embed(["订单", "退款"])
    second = await client.embed(["订单", "退款"])

    assert first == second
    assert all(len(vector) == 8 for vector in first)
    assert first[0] != first[1]


async def test_http_embedding_batches() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        calls.append(len(payload["input"]))
        return httpx.Response(
            200,
            json={
                "data": [
                    {"embedding": [0.1, 0.2, 0.3, 0.4]} for _ in payload["input"]
                ]
            },
        )

    texts = [f"text-{index}" for index in range(BATCH_SIZE + 3)]
    client = http_client(handler)

    vectors = await client.embed(texts)

    assert len(vectors) == len(texts)
    assert calls == [BATCH_SIZE, 3]


async def test_dimension_mismatch_fails() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"embedding": [0.1, 0.2]}]})

    with pytest.raises(EmbeddingUnavailable):
        await http_client(handler, dimensions=4).embed(["x"])


async def test_upstream_error_fails() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={})

    with pytest.raises(EmbeddingUnavailable):
        await http_client(handler).embed(["x"])
