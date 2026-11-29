from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

ANTHROPIC_VERSION = "2023-06-01"
EMBEDDING_BATCH_SIZE = 32


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    tool_call_id: str
    name: str
    arguments: dict[str, Any]
    content: str


@dataclass(frozen=True)
class ChatRequest:
    system: str
    prompt: str
    model: str
    temperature: float = 0.2
    max_tokens: int = 1024
    tools: list[ToolSpec] | None = None
    tool_results: list[ToolResult] | None = None


@dataclass(frozen=True)
class ChatResult:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    tool_calls: tuple[ToolCall, ...] = ()
    stop_reason: str | None = None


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
        payload: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "system": request.system,
            "messages": _anthropic_messages(request),
        }
        if request.tools:
            payload["tools"] = [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.input_schema,
                }
                for tool in request.tools
            ]
        try:
            response = await self._client.post(
                "/v1/messages",
                headers={
                    "x-api-key": self._api_key,
                    "anthropic-version": ANTHROPIC_VERSION,
                    "content-type": "application/json",
                },
                json=payload,
            )
        except httpx.HTTPError as exc:
            raise ModelUnavailable(f"model request failed: {type(exc).__name__}") from exc
        _raise_for_status(response)
        try:
            data = response.json()
        except ValueError as exc:
            raise ModelUnavailable("model returned non-JSON", permanent=True) from exc
        blocks = data.get("content") if isinstance(data, dict) else None
        if not isinstance(blocks, list):
            raise ModelUnavailable("model response has invalid content", permanent=True)
        text = "".join(
            str(block.get("text", ""))
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "text"
        )
        tool_calls = tuple(
            _anthropic_tool_call(block)
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "tool_use"
        )
        if not text.strip() and not tool_calls:
            raise ModelUnavailable("model response has no content", permanent=True)
        usage = data.get("usage") if isinstance(data, dict) else None
        return ChatResult(
            text=text.strip(),
            model=str(data.get("model", request.model)),
            input_tokens=int(usage.get("input_tokens", 0)) if usage else 0,
            output_tokens=int(usage.get("output_tokens", 0)) if usage else 0,
            tool_calls=tool_calls,
            stop_reason=data.get("stop_reason"),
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
        payload: dict[str, Any] = {
            "model": request.model,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "messages": _openai_messages(request),
        }
        if request.tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.input_schema,
                    },
                }
                for tool in request.tools
            ]
        try:
            response = await self._client.post("/v1/chat/completions", json=payload)
        except httpx.HTTPError as exc:
            raise ModelUnavailable(f"model request failed: {type(exc).__name__}") from exc
        _raise_for_status(response)
        try:
            data = response.json()
            message = data["choices"][0]["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ModelUnavailable("model response is invalid", permanent=True) from exc
        text = message.get("content") or ""
        tool_calls = tuple(
            _openai_tool_call(item) for item in message.get("tool_calls") or []
        )
        if not isinstance(text, str) or (not text.strip() and not tool_calls):
            raise ModelUnavailable("model response has no content", permanent=True)
        usage = data.get("usage") or {}
        return ChatResult(
            text=text.strip(),
            model=str(data.get("model", request.model)),
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            tool_calls=tool_calls,
            stop_reason=data["choices"][0].get("finish_reason"),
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


def _anthropic_messages(request: ChatRequest) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = [{"role": "user", "content": request.prompt}]
    if request.tool_results:
        messages.append(
            {
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "id": item.tool_call_id,
                        "name": item.name,
                        "input": item.arguments,
                    }
                    for item in request.tool_results
                ],
            }
        )
        messages.append(
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": item.tool_call_id,
                        "content": item.content,
                    }
                    for item in request.tool_results
                ],
            }
        )
    return messages


def _openai_messages(request: ChatRequest) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": request.system},
        {"role": "user", "content": request.prompt},
    ]
    if request.tool_results:
        messages.append(
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": item.tool_call_id,
                        "type": "function",
                        "function": {
                            "name": item.name,
                            "arguments": json.dumps(item.arguments, ensure_ascii=False),
                        },
                    }
                    for item in request.tool_results
                ],
            }
        )
        messages.extend(
            {
                "role": "tool",
                "tool_call_id": item.tool_call_id,
                "content": item.content,
            }
            for item in request.tool_results
        )
    return messages


def _anthropic_tool_call(block: dict[str, Any]) -> ToolCall:
    raw_input = block.get("input")
    arguments: dict[str, Any] = raw_input if isinstance(raw_input, dict) else {}
    return ToolCall(
        id=str(block.get("id", "")),
        name=str(block.get("name", "")),
        arguments=arguments,
    )


def _openai_tool_call(item: object) -> ToolCall:
    if not isinstance(item, dict):
        raise ModelUnavailable("model returned an invalid tool call", permanent=True)
    raw_function = item.get("function")
    function: dict[str, Any] = raw_function if isinstance(raw_function, dict) else {}
    raw_arguments = function.get("arguments", "{}")
    try:
        arguments = (
            json.loads(raw_arguments) if isinstance(raw_arguments, str) else raw_arguments
        )
    except ValueError as exc:
        raise ModelUnavailable(
            "model returned malformed tool arguments", permanent=True
        ) from exc
    if not isinstance(arguments, dict):
        raise ModelUnavailable("model returned non-object tool arguments", permanent=True)
    return ToolCall(
        id=str(item.get("id", "")),
        name=str(function.get("name", "")),
        arguments=arguments,
    )


def _estimate_tokens(texts: list[str]) -> int:
    return sum(max(1, len(text) // 4) for text in texts)
