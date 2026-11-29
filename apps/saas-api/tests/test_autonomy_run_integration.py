from __future__ import annotations

import io
import uuid
from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool
from test_autonomy_delivery import FakeSender
from test_runtime_service import FakeModel, run_event, seed_conversation

from saas_api.common.config import Settings
from saas_api.common.logging import JsonLogger
from saas_api.modules.agent_management.repositories import (
    AgentsRepository,
    AgentVersionsRepository,
)
from saas_api.modules.agent_management.snapshot import checksum, normalize
from saas_api.modules.agent_runtime.delivery import DraftService
from saas_api.modules.agent_runtime.service import AgentRunService
from support import create_tenant, fetch_one

pytestmark = pytest.mark.usefixtures("clean_db")


async def _seed_agent(
    admin_pool: AsyncConnectionPool, tenant: dict[str, Any], autonomy: str
) -> dict[str, Any]:
    snapshot = normalize({"instructions": "你是客服", "autonomy": autonomy})
    async with admin_pool.connection() as conn:
        async with conn.transaction():
            agent = await AgentsRepository(conn).create(
                tenant_id=tenant["tenant_id"],
                workspace_id=tenant["workspace_ids"][0],
                name=f"Support-{uuid.uuid4()}",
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
            await AgentsRepository(conn).set_active_version(agent.id, version.id)
    return {"agent_id": agent.id, "version_id": version.id}


async def _run(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    autonomy: str,
) -> tuple[FakeSender, Any]:
    tenant = await create_tenant(admin_pool, f"Autonomy {autonomy}", suffixes=("a",))
    agent = await _seed_agent(admin_pool, tenant, autonomy)
    conversation_id = await seed_conversation(admin_pool, tenant)
    sender = FakeSender()
    drafts = DraftService(
        app_pool,
        settings,
        JsonLogger("test", io.StringIO()),
        reply_sender=sender,  # type: ignore[arg-type]
    )
    service = AgentRunService(
        app_pool,
        settings,
        JsonLogger("test", io.StringIO()),
        model_client=FakeModel(text="建议回复"),
        draft_service=drafts,
    )
    outcome = await service.handle_requested(
        run_event(tenant, conversation_id=conversation_id, agent_id=agent["agent_id"])
    )
    return sender, outcome


async def test_a1_run_creates_pending_draft(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    sender, outcome = await _run(app_pool, admin_pool, settings, "A1")

    draft = await fetch_one(admin_pool, "SELECT state FROM agent.reply_drafts")
    assert outcome == "succeeded"
    assert draft == {"state": "pending"}
    assert sender.notes and sender.sent == []


async def test_customer_request_triggers_handoff_instead_of_draft(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant = await create_tenant(admin_pool, "Handoff Rules", suffixes=("a",))
    agent = await _seed_agent(admin_pool, tenant, "A1")
    conversation_id = await seed_conversation(
        admin_pool, tenant, messages=[("incoming", "我要转人工")]
    )
    sender = FakeSender()
    drafts = DraftService(
        app_pool,
        settings,
        JsonLogger("test", io.StringIO()),
        reply_sender=sender,  # type: ignore[arg-type]
    )
    service = AgentRunService(
        app_pool,
        settings,
        JsonLogger("test", io.StringIO()),
        model_client=FakeModel(text="建议回复"),
        draft_service=drafts,
    )

    await service.handle_requested(
        run_event(tenant, conversation_id=conversation_id, agent_id=agent["agent_id"])
    )

    handoff = await fetch_one(
        admin_pool, "SELECT reason, status FROM support.handoffs"
    )
    draft = await fetch_one(admin_pool, "SELECT state FROM agent.reply_drafts")
    assert handoff == {"reason": "customer_request", "status": "pending"}
    assert draft is None
    assert sender.sent == []


async def test_a2_run_sends_automatically(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    sender, outcome = await _run(app_pool, admin_pool, settings, "A2")

    draft = await fetch_one(admin_pool, "SELECT state FROM agent.reply_drafts")
    assert outcome == "succeeded"
    assert draft == {"state": "sent"}
    assert sender.sent == ["建议回复"]
