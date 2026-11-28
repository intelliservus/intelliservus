from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

ANTHROPIC_VERSION = "2023-06-01"


class ModelUnavailable(Exception):
    """模型不可用：无凭据、超时、上游错误或响应结构不符。"""


@dataclass(frozen=True)
class ModelRequest:
    system: str
    prompt: str
    model: str
    temperature: float = 0.2
    max_tokens: int = 1024


@dataclass(frozen=True)
class ModelResult:
    text: str
    model: str
    input_tokens: int
    output_tokens: int


class ModelClient(Protocol):
    async def complete(self, request: ModelRequest) -> ModelResult: ...


class AnthropicModelClient:
    """薄客户端：只封装 Messages API，供应商适配在 0010 抽取为网关。"""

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

    async def __aenter__(self) -> AnthropicModelClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def complete(self, request: ModelRequest) -> ModelResult:
        if not self._api_key:
            raise ModelUnavailable("MODEL_API_KEY is not configured")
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

        if response.status_code >= 400:
            raise ModelUnavailable(f"model returned {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise ModelUnavailable("model returned non-JSON") from exc

        text = _extract_text(data)
        if text is None:
            raise ModelUnavailable("model response has no text content")
        usage = data.get("usage") if isinstance(data, dict) else None
        return ModelResult(
            text=text,
            model=str(data.get("model", request.model)),
            input_tokens=int(usage.get("input_tokens", 0)) if usage else 0,
            output_tokens=int(usage.get("output_tokens", 0)) if usage else 0,
        )


def _extract_text(data: Any) -> str | None:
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
