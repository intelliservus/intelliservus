from __future__ import annotations

import io
from typing import Any
from uuid import uuid4

import pytest
from psycopg_pool import AsyncConnectionPool
from test_runtime_service import seed_agent, seed_conversation

from saas_api.common.config import Settings
from saas_api.common.errors import AppError
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.agent_runtime.repositories import AgentRunsRepository
from saas_api.modules.handoff.dto import HandoffSettingsRequest
from saas_api.modules.handoff.service import HandoffService
from saas_api.modules.support_adapter.repositories import OutboxEvent
from support import create_tenant, fetch_all, fetch_one

pytestmark = pytest.mark.usefixtures("clean_db")


class FakeSender:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def apply_handoff(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error


def _service(
    admin_pool: AsyncConnectionPool, settings: Settings, sender: FakeSender
) -> HandoffService:
    return HandoffService(
        admin_pool,
        settings,
        JsonLogger("test", io.StringIO()),
        reply_sender=sender,  # type: ignore[arg-type]
    )


async def _setup(
    admin_pool: AsyncConnectionPool,
) -> tuple[dict[str, Any], str, str]:
    tenant = await create_tenant(admin_pool, "Handoff Tenant", suffixes=("a",))
    agent = await seed_agent(admin_pool, tenant)
    conversation_id = await seed_conversation(admin_pool, tenant)
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        run_id = await AgentRunsRepository(conn).create_if_absent(
            tenant_id=tenant["tenant_id"],
            workspace_id=tenant["workspace_ids"][0],
            conversation_id=conversation_id,
            channel_id=None,
            input_message_id=str(uuid4()),
            agent_id=agent["agent_id"],
            agent_version_id=agent["version_id"],
            trace_id="trace-1",
        )
    assert run_id is not None
    return tenant, conversation_id, run_id


async def test_request_handoff_transitions_and_queues_sync(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, run_id = await _setup(admin_pool)
    sender = FakeSender()

    result = await _service(admin_pool, settings, sender).request_handoff(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        reason="customer_request",
        summary={"draft": "建议"},
    )

    assert result["handoff"]["status"] == "pending"
    assert result["offlineMessage"] is None
    conversation = await fetch_one(
        admin_pool, "SELECT ai_status, handoff_status FROM support.conversations"
    )
    assert conversation == {"ai_status": "pending_handoff", "handoff_status": "pending"}
    run = await fetch_one(admin_pool, "SELECT state FROM agent.agent_runs WHERE id = %s", [run_id])
    assert run == {"state": "cancelled"}
    events = await fetch_all(
        admin_pool,
        "SELECT event_type FROM integration.outbox_events WHERE event_type = 'handoff.sync'",
    )
    assert len(events) == 1


async def test_duplicate_handoff_is_idempotent(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _ = await _setup(admin_pool)
    service = _service(admin_pool, settings, FakeSender())
    kwargs = {
        "tenant_id": tenant["tenant_id"],
        "workspace_id": tenant["workspace_ids"][0],
        "conversation_id": conversation_id,
        "reason": "customer_request",
    }

    first = await service.request_handoff(**kwargs)
    second = await service.request_handoff(**kwargs)

    assert first["handoff"]["id"] == second["handoff"]["id"]
    rows = await fetch_all(admin_pool, "SELECT id FROM support.handoffs")
    assert len(rows) == 1


async def test_offline_handoff_records_message(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _ = await _setup(admin_pool)
    service = _service(admin_pool, settings, FakeSender())
    await service.put_settings(
        _principal(tenant["tenant_id"]),
        tenant["workspace_ids"][0],
        HandoffSettingsRequest(manual_offline=True),
    )

    result = await service.request_handoff(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        reason="customer_request",
    )

    assert result["offlineMessage"]["status"] == "pending"


async def test_sync_success_moves_to_awaiting_human(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _ = await _setup(admin_pool)
    sender = FakeSender()
    service = _service(admin_pool, settings, sender)
    requested = await service.request_handoff(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        reason="customer_request",
    )
    handoff_id = requested["handoff"]["id"]
    event = OutboxEvent(
        id=str(uuid4()),
        event_type="handoff.sync",
        schema_version=1,
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        trace_id="t",
        attempt=1,
        retry_of=None,
        payload={"handoff_id": handoff_id},
    )

    outcome = await service.sync_handoff(event)

    assert outcome == "synced"
    assert sender.calls
    conversation = await fetch_one(
        admin_pool, "SELECT ai_status, handoff_status FROM support.conversations"
    )
    assert conversation == {"ai_status": "awaiting_human", "handoff_status": "awaiting"}
    handoff = await fetch_one(admin_pool, "SELECT status FROM support.handoffs")
    assert handoff == {"status": "synced"}


async def test_sync_failure_is_recorded(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _ = await _setup(admin_pool)
    sender = FakeSender(error=RuntimeError("chatwoot down"))
    service = _service(admin_pool, settings, sender)
    requested = await service.request_handoff(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        reason="customer_request",
    )
    event = OutboxEvent(
        id=str(uuid4()),
        event_type="handoff.sync",
        schema_version=1,
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        trace_id="t",
        attempt=1,
        retry_of=None,
        payload={"handoff_id": requested["handoff"]["id"]},
    )

    with pytest.raises(RuntimeError):
        await service.sync_handoff(event)

    handoff = await fetch_one(
        admin_pool, "SELECT status, attempts FROM support.handoffs"
    )
    assert handoff == {"status": "pending", "attempts": 1}


async def test_reverse_sync_and_recovery(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _ = await _setup(admin_pool)
    service = _service(admin_pool, settings, FakeSender())
    await service.request_handoff(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        reason="customer_request",
    )
    external_id = (
        await fetch_one(admin_pool, "SELECT external_id FROM support.conversations")
    )["external_id"]

    await service.apply_conversation_event(
        tenant["tenant_id"],
        tenant["workspace_ids"][0],
        external_id,
        assignee_type="agent_bot",
        status=None,
    )
    state = await fetch_one(admin_pool, "SELECT ai_status FROM support.conversations")
    assert state == {"ai_status": "pending_handoff"}

    await service.apply_conversation_event(
        tenant["tenant_id"],
        tenant["workspace_ids"][0],
        external_id,
        assignee_type="user",
        status=None,
    )
    state = await fetch_one(admin_pool, "SELECT ai_status FROM support.conversations")
    assert state == {"ai_status": "human_processing"}

    await service.put_settings(
        _principal(tenant["tenant_id"]),
        tenant["workspace_ids"][0],
        HandoffSettingsRequest(recovery_strategy="resume_ai"),
    )
    await service.apply_conversation_event(
        tenant["tenant_id"],
        tenant["workspace_ids"][0],
        external_id,
        assignee_type=None,
        status="resolved",
    )
    state = await fetch_one(admin_pool, "SELECT ai_status FROM support.conversations")
    assert state == {"ai_status": "ai_replied"}


async def test_offline_queue_claim_and_close(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _ = await _setup(admin_pool)
    service = _service(admin_pool, settings, FakeSender())
    await service.put_settings(
        _principal(tenant["tenant_id"]),
        tenant["workspace_ids"][0],
        HandoffSettingsRequest(manual_offline=True),
    )
    requested = await service.request_handoff(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        reason="customer_request",
    )
    message_id = requested["offlineMessage"]["id"]
    principal = _principal(tenant["tenant_id"])

    listed = await service.list_offline(
        principal, tenant["workspace_ids"][0], "pending"
    )
    claimed = await service.claim_offline(
        principal, tenant["workspace_ids"][0], message_id
    )
    with pytest.raises(AppError):
        await service.claim_offline(
            _principal(tenant["tenant_id"]), tenant["workspace_ids"][0], message_id
        )
    await service.close_offline(principal, tenant["workspace_ids"][0], message_id)

    assert len(listed) == 1
    assert claimed["status"] == "claimed"


def _principal(tenant_id: str) -> Any:
    from saas_api.modules.auth.principal import AuthenticatedUser

    return AuthenticatedUser(
        user_id="11111111-1111-1111-1111-111111111111",
        scope="tenant",
        tenant_id=tenant_id,
        permissions=["handoff:read", "handoff:manage"],
        jti="test",
    )
