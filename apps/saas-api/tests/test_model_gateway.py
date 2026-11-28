from __future__ import annotations

import io
import json
from uuid import uuid4

import httpx
import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.common.config import Settings
from saas_api.common.logging import JsonLogger
from saas_api.modules.model_gateway.gateway import ModelGateway
from saas_api.modules.model_gateway.providers import (
    ChatRequest,
    ChatResult,
    EmbeddingResult,
    ModelUnavailable,
    OpenAICompatibleChatProvider,
    OpenAICompatibleEmbeddingProvider,
)
from saas_api.modules.model_gateway.usage import UsageContext
from support import create_tenant, fetch_all

PRICING = json.dumps(
    {
        "fake-chat": {
            "input_per_1m": 1_000_000,
            "output_per_1m": 2_000_000,
            "embedding_per_1m": 1_000_000,
        }
    }
)


class FakeChatProvider:
    def __init__(
        self,
        *,
        failures: int = 0,
        permanent: bool = False,
        text: str = "建议回复",
        input_tokens: int = 10,
        output_tokens: int = 5,
    ) -> None:
        self.failures = failures
        self.permanent = permanent
        self.text = text
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.calls = 0

    async def complete(self, request: ChatRequest) -> ChatResult:
        self.calls += 1
        if self.calls <= self.failures:
            raise ModelUnavailable("boom", permanent=self.permanent)
        return ChatResult(
            text=self.text,
            model=request.model,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
        )


class FakeEmbeddingProvider:
    def __init__(self, dimensions: int = 1024) -> None:
        self.dimensions = dimensions
        self.calls = 0

    async def embed(self, texts: list[str]) -> EmbeddingResult:
        self.calls += 1
        return EmbeddingResult(
            vectors=[[0.1] * self.dimensions for _ in texts], tokens=3 * len(texts)
        )


def gateway_of(
    pool: AsyncConnectionPool,
    settings: Settings,
    *,
    chat: FakeChatProvider | None = None,
    embedding: FakeEmbeddingProvider | None = None,
) -> ModelGateway:
    return ModelGateway(
        pool,
        settings.model_copy(update={"model_pricing_json": PRICING}),
        JsonLogger("test", io.StringIO()),
        chat_provider=chat,
        embedding_provider=embedding,
        retry_base_seconds=0.0,
    )


async def test_retries_transient_errors(
    app_pool: AsyncConnectionPool, settings: Settings, clean_db: None
) -> None:
    chat = FakeChatProvider(failures=2)
    gateway = gateway_of(app_pool, settings, chat=chat)
    context = UsageContext(str(uuid4()), str(uuid4()))

    result = await gateway.chat(
        ChatRequest(system="s", prompt="p", model="fake-chat"), context
    )

    assert result.text == "建议回复"
    assert chat.calls == 3


async def test_permanent_error_is_not_retried(
    app_pool: AsyncConnectionPool, settings: Settings, clean_db: None
) -> None:
    chat = FakeChatProvider(failures=1, permanent=True)
    gateway = gateway_of(app_pool, settings, chat=chat)
    context = UsageContext(str(uuid4()), str(uuid4()))

    with pytest.raises(ModelUnavailable) as exc:
        await gateway.chat(ChatRequest(system="s", prompt="p", model="fake-chat"), context)

    assert exc.value.permanent is True
    assert chat.calls == 1


async def test_chat_usage_is_recorded(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Usage Tenant", suffixes=("a",))
    run_id = str(uuid4())
    gateway = gateway_of(app_pool, settings, chat=FakeChatProvider())
    context = UsageContext(tenant["tenant_id"], tenant["workspace_ids"][0], run_id)

    await gateway.chat(ChatRequest(system="s", prompt="p", model="fake-chat"), context)

    rows = await fetch_all(
        admin_pool,
        "SELECT usage_type, quantity, unit_cost, amount, agent_run_id "
        "FROM analytics.usage_ledger ORDER BY usage_type",
    )
    assert [row["usage_type"] for row in rows] == ["chat_input", "chat_output"]
    assert [int(row["quantity"]) for row in rows] == [10, 5]
    assert [float(row["amount"]) for row in rows] == [10.0, 10.0]
    assert all(str(row["agent_run_id"]) == run_id for row in rows)


async def test_embedding_usage_is_recorded(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Embed Usage", suffixes=("a",))
    gateway = gateway_of(app_pool, settings, embedding=FakeEmbeddingProvider())
    context = UsageContext(tenant["tenant_id"], tenant["workspace_ids"][0])

    await gateway.embed(["a", "b"], context)

    row = await fetch_all(
        admin_pool, "SELECT usage_type, quantity FROM analytics.usage_ledger"
    )
    assert row == [{"usage_type": "embedding", "quantity": 6}]


async def test_usage_ledger_is_append_only(
    admin_pool: AsyncConnectionPool, clean_db: None
) -> None:
    import psycopg

    from support import execute

    await execute(
        admin_pool,
        """
        INSERT INTO analytics.usage_ledger
          (tenant_id, workspace_id, provider, model, usage_type, quantity)
        VALUES (%s, %s, 'test', 'm', 'embedding', 1)
        """,
        [str(uuid4()), str(uuid4())],
    )
    with pytest.raises(psycopg.Error, match="append-only"):
        await execute(admin_pool, "UPDATE analytics.usage_ledger SET amount = 0")


async def test_openai_chat_adapter_parses_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(
            200,
            json={
                "model": "gpt-test",
                "choices": [{"message": {"content": "hello"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 4},
            },
        )

    async with OpenAICompatibleChatProvider(
        base_url="https://model.test",
        api_key="k",
        transport=httpx.MockTransport(handler),
    ) as provider:
        result = await provider.complete(
            ChatRequest(system="s", prompt="p", model="gpt-test")
        )

    assert result.text == "hello"
    assert result.input_tokens == 3
    assert result.output_tokens == 4


async def test_openai_embedding_adapter_reports_tokens() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "data": [{"embedding": [0.1, 0.2]} for _ in payload["input"]],
                "usage": {"total_tokens": 9},
            },
        )

    provider = OpenAICompatibleEmbeddingProvider(
        base_url="https://model.test",
        model="emb",
        api_key="k",
        dimensions=2,
        transport=httpx.MockTransport(handler),
    )
    result = await provider.embed(["a", "b"])

    assert len(result.vectors) == 2
    assert result.tokens == 9
    await provider.aclose()


async def test_runtime_records_usage_with_run_id(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    from test_runtime_service import run_event, seed_agent, seed_conversation

    from saas_api.modules.agent_runtime.service import AgentRunService

    tenant = await create_tenant(admin_pool, "Gateway Runtime", suffixes=("a",))
    agent = await seed_agent(admin_pool, tenant)
    conversation_id = await seed_conversation(admin_pool, tenant)
    gateway = gateway_of(app_pool, settings, chat=FakeChatProvider())
    service = AgentRunService(
        app_pool, settings, JsonLogger("test", io.StringIO()), gateway=gateway
    )

    outcome = await service.handle_requested(
        run_event(tenant, conversation_id=conversation_id, agent_id=agent["agent_id"])
    )

    assert outcome == "succeeded"
    rows = await fetch_all(
        admin_pool,
        "SELECT usage_type, agent_run_id FROM analytics.usage_ledger ORDER BY usage_type",
    )
    assert [row["usage_type"] for row in rows] == ["chat_input", "chat_output"]
    assert all(row["agent_run_id"] is not None for row in rows)


async def test_ingestion_records_embedding_usage(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    from saas_api.modules.auth.principal import AuthenticatedUser
    from saas_api.modules.knowledge.service import KnowledgeService
    from support import InMemoryObjectStore

    tenant = await create_tenant(admin_pool, "Gateway Ingest", suffixes=("a",))
    gateway = gateway_of(app_pool, settings, embedding=FakeEmbeddingProvider())
    service = KnowledgeService(
        app_pool,
        settings,
        JsonLogger("test", io.StringIO()),
        object_store=InMemoryObjectStore(),
        gateway=gateway,
        parser_isolated=False,
    )
    principal = AuthenticatedUser(
        user_id=str(uuid4()),
        scope="tenant",
        tenant_id=tenant["tenant_id"],
        permissions=["knowledge:manage"],
        jti="t",
    )
    kb = await service.create_kb(principal, tenant["workspace_ids"][0], "KB")
    result = await service.ingest_file(
        principal, kb["id"], filename="a.txt", content=b"refund within 7 days"
    )
    from test_knowledge_ingestion import ingest_event as make_event

    assert await service.handle_ingest(make_event(result["jobId"], tenant)) == "succeeded"

    rows = await fetch_all(
        admin_pool,
        "SELECT usage_type, quantity, workspace_id FROM analytics.usage_ledger",
    )
    assert len(rows) == 1
    assert rows[0]["usage_type"] == "embedding"
    assert int(rows[0]["quantity"]) > 0
    assert str(rows[0]["workspace_id"]) == tenant["workspace_ids"][0]
