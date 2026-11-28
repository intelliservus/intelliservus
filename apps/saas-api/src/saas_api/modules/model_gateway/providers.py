from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from typing import Protocol

import httpx

ANTHROPIC_VERSION = "2023-06-01"
EMBEDDING_BATCH_SIZE = 32


@dataclass(frozen=True)
class ChatRequest:
    system: str
    prompt: str
    model: str
    temperature: float = 0.2
    max_tokens: int = 1024


@dataclass(frozen=True)
class ChatResult:
    text: str
    model: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: list[list[float]]
    tokens: int


class ModelUnavailable(Exception):
    def __init__(self, message: str, *, permanent: bool = False) -> None:
        super().__init__(message)
        self.permanent = permanent


class ChatProvider(Protocol):
    async def complete(self, request: ChatRequest) -> ChatResult: ...


class EmbeddingProvider(Protocol):
    async def embed(self, texts: list[str]) -> EmbeddingResult: ...


class AnthropicChatProvider:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> object:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def complete(self, request: ChatRequest) -> ChatResult:
        if not self._api_key:
            raise ModelUnavailable("MODEL_API_KEY is not configured", permanent=True)
        try:
            response = await self._client.post(
                "/v1/messages",
                headers={
                    "x-api-key": self._api_key,
                    "anthropic-version": ANTHROPIC_VERSION,
                    "content-type": "application/json",
                },
                json={
                    "model": request.model,
                    "max_tokens": request.max_tokens,
                    "temperature": request.temperature,
                    "system": request.system,
                    "messages": [{"role": "user", "content": request.prompt}],
                },
            )
        except httpx.HTTPError as exc:
            raise ModelUnavailable(f"model request failed: {type(exc).__name__}") from exc
        _raise_for_status(response)
        try:
            data = response.json()
        except ValueError as exc:
            raise ModelUnavailable("model returned non-JSON", permanent=True) from exc
        text = _extract_anthropic_text(data)
        if text is None:
            raise ModelUnavailable("model response has no text content", permanent=True)
        usage = data.get("usage") if isinstance(data, dict) else None
        return ChatResult(
            text=text,
            model=str(data.get("model", request.model)),
            input_tokens=int(usage.get("input_tokens", 0)) if usage else 0,
            output_tokens=int(usage.get("output_tokens", 0)) if usage else 0,
        )


class OpenAICompatibleChatProvider:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> object:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def complete(self, request: ChatRequest) -> ChatResult:
        if not self._api_key:
            raise ModelUnavailable("MODEL_API_KEY is not configured", permanent=True)
        try:
            response = await self._client.post(
                "/v1/chat/completions",
                json={
                    "model": request.model,
                    "temperature": request.temperature,
                    "max_tokens": request.max_tokens,
                    "messages": [
                        {"role": "system", "content": request.system},
                        {"role": "user", "content": request.prompt},
                    ],
                },
            )
        except httpx.HTTPError as exc:
            raise ModelUnavailable(f"model request failed: {type(exc).__name__}") from exc
        _raise_for_status(response)
        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ModelUnavailable("model response is invalid", permanent=True) from exc
        if not isinstance(text, str) or not text.strip():
            raise ModelUnavailable("model response has no text content", permanent=True)
        usage = data.get("usage") or {}
        return ChatResult(
            text=text.strip(),
            model=str(data.get("model", request.model)),
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
        )


class OpenAICompatibleEmbeddingProvider:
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
        self._model = model
        self._dimensions = dimensions
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> object:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def embed(self, texts: list[str]) -> EmbeddingResult:
        vectors: list[list[float]] = []
        tokens = 0
        for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
            batch = texts[start : start + EMBEDDING_BATCH_SIZE]
            try:
                response = await self._client.post(
                    "/v1/embeddings", json={"model": self._model, "input": batch}
                )
            except httpx.HTTPError as exc:
                raise ModelUnavailable(
                    f"embedding request failed: {type(exc).__name__}"
                ) from exc
            _raise_for_status(response)
            try:
                data = response.json()
                batch_vectors = [item["embedding"] for item in data["data"]]
            except (ValueError, KeyError, TypeError) as exc:
                raise ModelUnavailable("embedding response is invalid", permanent=True) from exc
            for vector in batch_vectors:
                if len(vector) != self._dimensions:
                    raise ModelUnavailable(
                        "embedding dimension mismatch", permanent=True
                    )
                vectors.append([float(value) for value in vector])
            usage = data.get("usage") or {}
            tokens += int(usage.get("total_tokens", 0)) or _estimate_tokens(batch)
        if len(vectors) != len(texts):
            raise ModelUnavailable("embedding count mismatch", permanent=True)
        return EmbeddingResult(vectors=vectors, tokens=tokens)


class HashEmbeddingProvider:
    """本地确定性实现：无外部服务时保证流水线可跑通，不具语义能力。"""

    def __init__(self, dimensions: int = 1024) -> None:
        self._dimensions = dimensions

    async def embed(self, texts: list[str]) -> EmbeddingResult:
        return EmbeddingResult(
            vectors=[self._vector(text) for text in texts],
            tokens=_estimate_tokens(texts),
        )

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


def _raise_for_status(response: httpx.Response) -> None:
    if response.status_code < 400:
        return
    permanent = response.status_code not in (429,) and response.status_code < 500
    raise ModelUnavailable(
        f"model returned {response.status_code}", permanent=permanent
    )


def _extract_anthropic_text(data: object) -> str | None:
    if not isinstance(data, dict):
        return None
    content = data.get("content")
    if not isinstance(content, list):
        return None
    parts = [
        block.get("text", "")
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    ]
    text = "".join(str(part) for part in parts).strip()
    return text or None


def _estimate_tokens(texts: list[str]) -> int:
    return sum(max(1, len(text) // 4) for text in texts)
