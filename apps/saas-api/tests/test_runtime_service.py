from __future__ import annotations

import io
import json
from typing import Any
from uuid import uuid4

from psycopg_pool import AsyncConnectionPool
from test_knowledge_retrieval import seed_kb_version

from saas_api.common.config import Settings
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.agent_management.repositories import (
    AgentsRepository,
    AgentVersionsRepository,
)
from saas_api.modules.agent_management.snapshot import checksum, normalize
from saas_api.modules.agent_runtime.model import ModelRequest, ModelResult, ModelUnavailable
from saas_api.modules.agent_runtime.repositories import AgentRunsRepository
from saas_api.modules.agent_runtime.service import AgentRunService
from saas_api.modules.support_adapter.repositories import OutboxEvent
from support import create_tenant, execute, fetch_all, fetch_one, insert_returning


class FakeModel:
    def __init__(
        self, *, text: str = "建议：请提供订单号", error: Exception | None = None
    ) -> None:
        self.requests: list[ModelRequest] = []
        self._text = text
        self._error = error

    async def complete(self, request: ModelRequest) -> ModelResult:
        self.requests.append(request)
        if self._error is not None:
            raise self._error
        return ModelResult(
            text=self._text, model="fake-model", input_tokens=10, output_tokens=20
        )


def build_service(
    pool: AsyncConnectionPool, settings: Settings, model: FakeModel
) -> AgentRunService:
    return AgentRunService(
        pool, settings, JsonLogger("test", io.StringIO()), model_client=model
    )


async def seed_agent(
    admin_pool: AsyncConnectionPool,
    tenant: dict[str, Any],
    *,
    name: str = "Support",
    instructions: str = "你是客服",
    publish: bool = True,
    kb_version_id: str | None = None,
) -> dict[str, Any]:
    draft: dict[str, Any] = {"instructions": instructions}
    if kb_version_id:
        draft["knowledge_base_version_id"] = kb_version_id
    snapshot = normalize(draft)
    async with admin_pool.connection() as conn:
        async with conn.transaction():
            agent = await AgentsRepository(conn).create(
                tenant_id=tenant["tenant_id"],
                workspace_id=tenant["workspace_ids"][0],
                name=name,
                draft_snapshot=snapshot,
            )
            version = await AgentVersionsRepository(conn).create(
                agent_id=agent.id,
                tenant_id=tenant["tenant_id"],
                workspace_id=tenant["workspace_ids"][0],
                version_no=1,
                snapshot=snapshot,
                checksum=checksum(snapshot),
                created_by=None,
            )
            if publish:
                await AgentsRepository(conn).set_active_version(agent.id, version.id)
    return {"agent_id": agent.id, "version_id": version.id}


async def seed_conversation(
    admin_pool: AsyncConnectionPool,
    tenant: dict[str, Any],
    *,
    messages: list[tuple[str, str]] | None = None,
) -> str:
    conversation_id = await insert_returning(
        admin_pool,
        """
        INSERT INTO support.conversations (tenant_id, workspace_id, external_id)
        VALUES (%s, %s, '5') RETURNING id
        """,
        [tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    messages = messages or [("incoming", "你好"), ("outgoing", "您好"), ("incoming", "查一下订单")]
    for index, (direction, content) in enumerate(messages):
        delivery_id = await insert_returning(
            admin_pool,
            """
            INSERT INTO integration.webhook_deliveries
              (provider, account_id, delivery_key, event_type)
            VALUES ('chatwoot', '1', %s, 'message_created') RETURNING id
            """,
            [f"run-delivery-{uuid4()}"],
        )
        payload = {
            "event": "message_created",
            "id": 100 + index,
            "account_id": "1",
            "inbox_id": "9",
            "conversation_id": "5",
            "message_type": direction,
            "private": False,
            "content": content,
            "sender_type": "contact" if direction == "incoming" else None,
        }
        await execute(
            admin_pool,
            """
            INSERT INTO support.support_events
              (delivery_id, event_type, payload, status, trace_id, provider_created_at)
            VALUES (%s, 'message_created', %s::jsonb, 'published', 'trace-1', now())
            """,
            [delivery_id, json.dumps(payload)],
        )
    return str(conversation_id)


def run_event(
    tenant: dict[str, Any],
    *,
    conversation_id: str,
    agent_id: str,
    message_id: str | None = None,
) -> OutboxEvent:
    return OutboxEvent(
        id=str(uuid4()),
        event_type="agent.run.requested",
        schema_version=1,
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        trace_id="trace-run",
        attempt=1,
        retry_of=None,
        payload={
            "conversation_id": conversation_id,
            "message_id": message_id or str(uuid4()),
            "channel_id": None,
            "agent_id": agent_id,
        },
    )


async def test_run_succeeds_and_writes_shadow_draft(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Runtime Tenant", suffixes=("a",))
    agent = await seed_agent(admin_pool, tenant)
    conversation_id = await seed_conversation(admin_pool, tenant)
    model = FakeModel()

    outcome = await build_service(app_pool, settings, model).handle_requested(
        run_event(tenant, conversation_id=conversation_id, agent_id=agent["agent_id"])
    )

    assert outcome == "succeeded"
    run = await fetch_one(
        admin_pool,
        "SELECT state, output_draft, model, input_tokens, output_tokens, "
        "agent_version_id, trace_id FROM agent.agent_runs",
    )
    assert run is not None
    assert run["state"] == "succeeded"
    assert run["output_draft"] == "建议：请提供订单号"
    assert run["model"] == "fake-model"
    assert run["input_tokens"] == 10
    assert str(run["agent_version_id"]) == agent["version_id"]
    assert run["trace_id"] == "trace-run"

    assert len(model.requests) == 1
    request = model.requests[0]
    assert "查一下订单" in request.prompt
    assert "<customer_messages>" in request.prompt
    assert "你是客服" in request.system
    assert request.model == "claude-sonnet-5-5"

    assert await fetch_all(admin_pool, "SELECT 1 FROM support.messages") == []
    conversations = await fetch_one(
        admin_pool, "SELECT count(*) AS total FROM support.conversations"
    )
    assert conversations == {"total": 1}


async def test_model_unavailable_marks_run_failed(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Degraded Tenant", suffixes=("a",))
    agent = await seed_agent(admin_pool, tenant)
    conversation_id = await seed_conversation(admin_pool, tenant)
    model = FakeModel(error=ModelUnavailable("down"))

    outcome = await build_service(app_pool, settings, model).handle_requested(
        run_event(tenant, conversation_id=conversation_id, agent_id=agent["agent_id"])
    )

    assert outcome == "failed"
    run = await fetch_one(
        admin_pool, "SELECT state, output_draft, error_code FROM agent.agent_runs"
    )
    assert run == {
        "state": "failed",
        "output_draft": None,
        "error_code": "MODEL_UNAVAILABLE",
    }


async def test_duplicate_event_does_not_execute_twice(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Duplicate Tenant", suffixes=("a",))
    agent = await seed_agent(admin_pool, tenant)
    conversation_id = await seed_conversation(admin_pool, tenant)
    model = FakeModel()
    message_id = str(uuid4())
    event = run_event(
        tenant,
        conversation_id=conversation_id,
        agent_id=agent["agent_id"],
        message_id=message_id,
    )
    service = build_service(app_pool, settings, model)

    first = await service.handle_requested(event)
    second = await service.handle_requested(event)

    assert first == "succeeded"
    assert second == "skipped"
    assert len(model.requests) == 1
    runs = await fetch_all(admin_pool, "SELECT id FROM agent.agent_runs")
    assert len(runs) == 1


async def test_unfinished_run_is_resumed(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Resume Tenant", suffixes=("a",))
    agent = await seed_agent(admin_pool, tenant)
    conversation_id = await seed_conversation(admin_pool, tenant)
    message_id = str(uuid4())
    async with admin_pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO agent.agent_runs
              (tenant_id, workspace_id, conversation_id, input_message_id,
               agent_id, agent_version_id, state)
            VALUES (%s, %s, %s, %s, %s, %s, 'running')
            """,
            [
                tenant["tenant_id"],
                tenant["workspace_ids"][0],
                conversation_id,
                message_id,
                agent["agent_id"],
                agent["version_id"],
            ],
        )

    outcome = await build_service(app_pool, settings, FakeModel()).handle_requested(
        run_event(
            tenant,
            conversation_id=conversation_id,
            agent_id=agent["agent_id"],
            message_id=message_id,
        )
    )

    assert outcome == "skipped"
    runs = await fetch_all(admin_pool, "SELECT state FROM agent.agent_runs")
    assert runs == [{"state": "running"}]

    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        reclaimed = await AgentRunsRepository(conn).reclaim_expired()
    runs = await fetch_all(
        admin_pool, "SELECT state, error_code FROM agent.agent_runs"
    )
    assert reclaimed == 1
    assert runs == [{"state": "failed", "error_code": "RUN_TIMEOUT"}]


async def test_agent_without_published_version_is_skipped(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Unpublished Runtime", suffixes=("a",))
    agent = await seed_agent(admin_pool, tenant, publish=False)
    conversation_id = await seed_conversation(admin_pool, tenant)

    outcome = await build_service(app_pool, settings, FakeModel()).handle_requested(
        run_event(tenant, conversation_id=conversation_id, agent_id=agent["agent_id"])
    )

    assert outcome == "skipped"
    assert await fetch_all(admin_pool, "SELECT 1 FROM agent.agent_runs") == []


async def test_run_uses_retrieval_and_records_citations(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "RAG Tenant", suffixes=("a",))
    seeded = await seed_kb_version(
        admin_pool,
        tenant,
        contents=["订单 A-100 已发货", "退货需在 7 天内"],
        settings=settings,
    )
    agent = await seed_agent(admin_pool, tenant, kb_version_id=seeded["kb_version_id"])
    conversation_id = await seed_conversation(
        admin_pool,
        tenant,
        messages=[("incoming", "订单 A-100 已发货")],
    )
    model = FakeModel()

    outcome = await build_service(app_pool, settings, model).handle_requested(
        run_event(tenant, conversation_id=conversation_id, agent_id=agent["agent_id"])
    )

    assert outcome == "succeeded"
    run = await fetch_one(
        admin_pool, "SELECT citations, retrieval FROM agent.agent_runs"
    )
    assert run is not None
    assert len(run["citations"]) >= 1
    citation = run["citations"][0]
    assert citation["chunkId"] == seeded["chunk_ids"][0]
    assert citation["documentVersionId"] == seeded["version_id"]
    assert run["retrieval"]["empty"] is False
    assert "<knowledge_sources>" in model.requests[0].prompt
    assert "[来源 1]" in model.requests[0].prompt


async def test_run_without_evidence_marks_retrieval_empty(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "RAG Empty", suffixes=("a",))
    seeded = await seed_kb_version(
        admin_pool, tenant, contents=["订单 A-100 已发货"], settings=settings
    )
    agent = await seed_agent(admin_pool, tenant, kb_version_id=seeded["kb_version_id"])
    conversation_id = await seed_conversation(
        admin_pool, tenant, messages=[("incoming", "zzzz-unrelated-query-zzzz")]
    )

    outcome = await build_service(app_pool, settings, FakeModel()).handle_requested(
        run_event(tenant, conversation_id=conversation_id, agent_id=agent["agent_id"])
    )

    assert outcome == "succeeded"
    run = await fetch_one(
        admin_pool, "SELECT citations, retrieval FROM agent.agent_runs"
    )
    assert run is not None
    assert run["citations"] == []
    assert run["retrieval"]["empty"] is True
