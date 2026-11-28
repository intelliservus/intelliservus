from __future__ import annotations

import hashlib
import struct
from typing import Protocol

import httpx

BATCH_SIZE = 32


class EmbeddingUnavailable(Exception):
    """embedding 服务不可用或返回结构不符。"""


class EmbeddingClient(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class HttpEmbeddingClient:
    """OpenAI 兼容的 embedding 端点（bge-m3 服务通常支持）。"""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        dimensions: int,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
        )
        self._model = model
        self._dimensions = dimensions

    async def aclose(self) -> None:
        await self._client.aclose()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = texts[start : start + BATCH_SIZE]
            try:
                response = await self._client.post(
                    "/v1/embeddings", json={"model": self._model, "input": batch}
                )
            except httpx.HTTPError as exc:
                raise EmbeddingUnavailable(f"embedding request failed: {exc}") from exc
            if response.status_code >= 400:
                raise EmbeddingUnavailable(
                    f"embedding returned {response.status_code}"
                )
            try:
                data = response.json()["data"]
                batch_vectors = [item["embedding"] for item in data]
            except (ValueError, KeyError, TypeError) as exc:
                raise EmbeddingUnavailable("embedding response is invalid") from exc
            for vector in batch_vectors:
                if len(vector) != self._dimensions:
                    raise EmbeddingUnavailable("embedding dimension mismatch")
                vectors.append([float(value) for value in vector])
        if len(vectors) != len(texts):
            raise EmbeddingUnavailable("embedding count mismatch")
        return vectors


class HashEmbeddingClient:
    """本地确定性实现：无外部服务时保证流水线可跑通，不具语义能力。"""

    def __init__(self, dimensions: int = 1024) -> None:
        self._dimensions = dimensions

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def _vector(self, text: str) -> list[float]:
        seed = hashlib.sha256(text.encode("utf-8")).digest()
        values: list[float] = []
        counter = 0
        while len(values) < self._dimensions:
            block = hashlib.sha256(seed + struct.pack(">I", counter)).digest()
            for index in range(0, len(block), 4):
                (number,) = struct.unpack(">I", block[index : index + 4])
                values.append((number / 0xFFFFFFFF) * 2 - 1)
                if len(values) == self._dimensions:
                    break
            counter += 1
        return values
