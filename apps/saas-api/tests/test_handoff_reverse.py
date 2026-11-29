from __future__ import annotations

from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool
from test_support_adapter_processing import BASE, StubResolver, build_service

from saas_api.database.transaction import tenant_context
from saas_api.modules.support_adapter.mapping import ChannelMapping
from saas_api.modules.support_adapter.repositories import ConversationsRepository
from support import create_tenant, fetch_all, fetch_one, insert_returning, seed_support_event

pytestmark = pytest.mark.usefixtures("clean_db")


async def _setup(
    admin_pool: AsyncConnectionPool,
) -> tuple[dict[str, Any], str]:
    tenant = await create_tenant(admin_pool, "Reverse Tenant", suffixes=("a",))
    channel_id = str(
        await insert_returning(
            admin_pool,
            """
            INSERT INTO support.channels (tenant_id, workspace_id, inbox_id)
            VALUES (%s, %s, '1') RETURNING id
            """,
            [tenant["tenant_id"], tenant["workspace_ids"][0]],
        )
    )
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        await ConversationsRepository(conn).ensure(
            tenant_id=tenant["tenant_id"],
            workspace_id=tenant["workspace_ids"][0],
            external_id="5",
            channel_id=channel_id,
        )
    return tenant, channel_id


def _event_payload(**overrides: Any) -> dict[str, Any]:
    payload = {
        "event": "conversation_updated",
        "id": 5,
        "account": {"id": 1},
        "inbox": {"id": 1},
        "status": "open",
        "meta": {"assignee": {"id": 3, "type": "user"}},
    }
    payload.update(overrides)
    return payload


async def _process(
    app_pool: AsyncConnectionPool,
    tenant: dict[str, Any],
    channel_id: str,
    payload: dict[str, Any],
) -> str:
    event = await seed_support_event(app_pool, payload)
    mapping = ChannelMapping(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        channel_id=channel_id,
    )
    service = build_service(app_pool, StubResolver(mapping))
    return await service.process(event)


async def test_human_assignee_moves_conversation_to_human_processing(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool
) -> None:
    tenant, channel_id = await _setup(admin_pool)

    outcome = await _process(app_pool, tenant, channel_id, _event_payload())

    assert outcome == "published"
    row = await fetch_one(
        admin_pool, "SELECT ai_status, handoff_status FROM support.conversations"
    )
    assert row == {"ai_status": "human_processing", "handoff_status": "human"}


async def test_agent_bot_assignee_is_ignored(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool
) -> None:
    tenant, channel_id = await _setup(admin_pool)

    await _process(
        app_pool,
        tenant,
        channel_id,
        _event_payload(meta={"assignee": {"id": 9, "type": "agent_bot"}}),
    )

    row = await fetch_one(admin_pool, "SELECT ai_status FROM support.conversations")
    assert row == {"ai_status": "ai_replied"}


async def test_resolved_event_applies_stay_silent(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool
) -> None:
    tenant, channel_id = await _setup(admin_pool)
    await _process(app_pool, tenant, channel_id, _event_payload())

    await _process(
        app_pool,
        tenant,
        channel_id,
        _event_payload(status="resolved", meta={}),
    )

    row = await fetch_one(admin_pool, "SELECT ai_status FROM support.conversations")
    assert row == {"ai_status": "human_closed"}


async def test_inbound_message_does_not_create_run_when_human_handling(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool
) -> None:
    tenant, channel_id = await _setup(admin_pool)
    await _process(app_pool, tenant, channel_id, _event_payload())

    outcome = await _process(app_pool, tenant, channel_id, BASE)

    assert outcome == "published"
    runs = await fetch_all(
        admin_pool,
        "SELECT 1 FROM integration.outbox_events WHERE event_type = 'agent.run.requested'",
    )
    assert runs == []
    messages = await fetch_all(admin_pool, "SELECT direction FROM support.messages")
    assert messages == [{"direction": "inbound"}]
