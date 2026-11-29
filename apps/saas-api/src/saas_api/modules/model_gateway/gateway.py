from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any, TypeVar

from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.logging import JsonLogger
from .pricing import load_pricing
from .providers import (
    AnthropicChatProvider,
    ChatProvider,
    ChatRequest,
    ChatResult,
    EmbeddingProvider,
    EmbeddingResult,
    HashEmbeddingProvider,
    ModelUnavailable,
    OpenAICompatibleChatProvider,
    OpenAICompatibleEmbeddingProvider,
)
from .usage import UsageContext, UsageRecorder

T = TypeVar("T")

ANTHROPIC_DEFAULT_URL = "https://api.anthropic.com"
OPENAI_DEFAULT_URL = "https://api.openai.com"


class ModelGateway:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        chat_provider: ChatProvider | None = None,
        embedding_provider: EmbeddingProvider | None = None,
        transport: Any = None,
        retry_base_seconds: float = 0.5,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._chat = chat_provider
        self._embedding = embedding_provider
        self._transport = transport
        self._retry_base = retry_base_seconds
        self._sleep = sleep
        self._recorder = UsageRecorder(
            pool, logger, load_pricing(settings.model_pricing_json)
        )

    # --- 对外接口 -------------------------------------------------------------

    async def chat(self, request: ChatRequest, usage: UsageContext) -> ChatResult:
        provider = self._chat_provider()
        scoped = replace(
            request, tenant_id=usage.tenant_id, workspace_id=usage.workspace_id
        )

        async def call() -> ChatResult:
            return await provider.complete(scoped)

        started = time.perf_counter()
        result = await self._retry(call)
        latency_ms = int((time.perf_counter() - started) * 1000)
        await self._recorder.record(
            usage,
            provider=self._provider_name(),
            model=result.model,
            usage_type="chat_input",
            quantity=result.input_tokens,
            latency_ms=latency_ms,
        )
        await self._recorder.record(
            usage,
            provider=self._provider_name(),
            model=result.model,
            usage_type="chat_output",
            quantity=result.output_tokens,
            latency_ms=latency_ms,
        )
        return result

    async def embed(self, texts: list[str], usage: UsageContext) -> EmbeddingResult:
        provider = self._embedding_provider()

        async def call() -> EmbeddingResult:
            return await provider.embed(
                texts,
                tenant_id=usage.tenant_id,
                workspace_id=usage.workspace_id,
            )

        started = time.perf_counter()
        result = await self._retry(call)
        latency_ms = int((time.perf_counter() - started) * 1000)
        await self._recorder.record(
            usage,
            provider=self._embedding_provider_name(),
            model=self._settings.embedding_model,
            usage_type="embedding",
            quantity=result.tokens,
            latency_ms=latency_ms,
        )
        return result

    async def aclose(self) -> None:
        for provider in (self._chat, self._embedding):
            close = getattr(provider, "aclose", None)
            if close is not None:
                await close()

    # --- 内部 -----------------------------------------------------------------

    async def _retry(self, call: Callable[[], Awaitable[T]]) -> T:
        attempts = self._settings.model_max_retries + 1
        for attempt in range(attempts):
            try:
                return await call()
            except ModelUnavailable as exc:
                if exc.permanent or attempt == attempts - 1:
                    raise
                await self._sleep(self._retry_base * (2**attempt))
        raise ModelUnavailable("model unavailable")

    def _chat_provider(self) -> ChatProvider:
        if self._chat is None:
            self._chat = self._build_chat_provider()
        return self._chat

    def _build_chat_provider(self) -> ChatProvider:
        if self._settings.model_provider == "openai":
            base_url = self._settings.model_base_url
            if not base_url or base_url == ANTHROPIC_DEFAULT_URL:
                base_url = OPENAI_DEFAULT_URL
            return OpenAICompatibleChatProvider(
                base_url=base_url,
                api_key=self._settings.model_api_key,
                timeout=float(self._settings.model_timeout_seconds),
                transport=self._transport,
                pool=self._pool,
                logger=self._logger,
            )
        return AnthropicChatProvider(
            base_url=self._settings.model_base_url or ANTHROPIC_DEFAULT_URL,
            api_key=self._settings.model_api_key,
            timeout=float(self._settings.model_timeout_seconds),
            transport=self._transport,
            pool=self._pool,
            logger=self._logger,
        )

    def _embedding_provider(self) -> EmbeddingProvider:
        if self._embedding is None:
            self._embedding = self._build_embedding_provider()
        return self._embedding

    def _build_embedding_provider(self) -> EmbeddingProvider:
        provider = self._settings.embedding_provider
        if provider == "hash" or (not provider and not self._settings.embedding_base_url):
            return HashEmbeddingProvider(self._settings.embedding_dimensions)
        return OpenAICompatibleEmbeddingProvider(
            base_url=self._settings.embedding_base_url or OPENAI_DEFAULT_URL,
            model=self._settings.embedding_model,
            api_key=self._settings.embedding_api_key,
            dimensions=self._settings.embedding_dimensions,
            timeout=float(self._settings.embedding_timeout_seconds),
            pool=self._pool,
            logger=self._logger,
            transport=self._transport,
        )

    def _provider_name(self) -> str:
        return "openai" if self._settings.model_provider == "openai" else "anthropic"

    def _embedding_provider_name(self) -> str:
        provider = self._settings.embedding_provider
        if provider:
            return provider
        return "openai" if self._settings.embedding_base_url else "hash"
