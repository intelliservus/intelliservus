from __future__ import annotations

from typing import Protocol

from ..model_gateway.providers import (
    EMBEDDING_BATCH_SIZE as BATCH_SIZE,
)
from ..model_gateway.providers import (
    HashEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
)
from ..model_gateway.providers import (
    ModelUnavailable as EmbeddingUnavailable,
)

__all__ = [
    "BATCH_SIZE",
    "EmbeddingClient",
    "EmbeddingUnavailable",
    "HashEmbeddingClient",
    "HttpEmbeddingClient",
]


class EmbeddingClient(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class HttpEmbeddingClient:
    """兼容包装：旧的注入点在测试中使用，生产走 ModelGateway。"""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        dimensions: int,
        timeout: float = 30.0,
        transport: object | None = None,
    ) -> None:
        self._provider = OpenAICompatibleEmbeddingProvider(
            base_url=base_url,
            model=model,
            api_key=api_key,
            dimensions=dimensions,
            timeout=timeout,
            transport=transport,  # type: ignore[arg-type]
        )

    async def aclose(self) -> None:
        await self._provider.aclose()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return (await self._provider.embed(texts)).vectors


class HashEmbeddingClient:
    def __init__(self, dimensions: int = 1024) -> None:
        self._provider = HashEmbeddingProvider(dimensions)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return (await self._provider.embed(texts)).vectors
