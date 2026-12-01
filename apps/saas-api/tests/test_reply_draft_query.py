from __future__ import annotations

from typing import Any
from uuid import uuid4

from psycopg_pool import AsyncConnectionPool

from support import auth, create_tenant, execute, login_tenant_member

DRAFTS = "/api/v1/workspaces/{}/reply-drafts"


async def seed_agent(pool: AsyncConnectionPool, tenant: dict[str, Any]) -> tuple[str, str]:
    agent_id = str(uuid4())
    version_id = str(uuid4())
    await execute(
        pool,
        "INSERT INTO agent.agents (id, tenant_id, workspace_id, name, status) "
        "VALUES (%s, %s, %s, 'Draft Agent', 'active')",
        [agent_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    await execute(
        pool,
        "INSERT INTO agent.agent_versions "
        "(id, agent_id, tenant_id, workspace_id, version_no, snapshot_json, checksum) "
        "VALUES (%s, %s, %s, %s, 1, '{}'::jsonb, 'sha256:d')",
        [version_id, agent_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    return agent_id, version_id


async def seed_conversation(pool: AsyncConnectionPool, tenant: dict[str, Any]) -> str:
    conversation_id = str(uuid4())
    await execute(
        pool,
        "INSERT INTO support.conversations "
        "(id, tenant_id, workspace_id, external_id, ai_status, state_version) "
        "VALUES (%s, %s, %s, 'conversation-d', 'ai_replied', 1)",
        [conversation_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    return conversation_id


async def seed_run(
    pool: AsyncConnectionPool,
    tenant: dict[str, Any],
    *,
    agent_id: str,
    version_id: str,
    conversation_id: str,
) -> str:
    run_id = str(uuid4())
    await execute(
        pool,
        """
        INSERT INTO agent.agent_runs
          (id, tenant_id, workspace_id, conversation_id, input_message_id,
           agent_id, agent_version_id, state, trace_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'succeeded', %s)
        """,
        [
            run_id,
            tenant["tenant_id"],
            tenant["workspace_ids"][0],
            conversation_id,
            str(uuid4()),
            agent_id,
            version_id,
            "trace-" + run_id[:8],
        ],
    )
    return run_id


async def seed_draft(
    pool: AsyncConnectionPool,
    tenant: dict[str, Any],
    *,
    run_id: str,
    conversation_id: str,
    state: str,
    created_at: str,
    content: str,
) -> str:
    draft_id = str(uuid4())
    await execute(
        pool,
        """
        INSERT INTO agent.reply_drafts
          (id, tenant_id, workspace_id, conversation_id, agent_run_id,
           content, state, source_autonomy, created_at, expires_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'A1', %s,
                now() + interval '30 minutes')
        """,
        [
            draft_id,
            tenant["tenant_id"],
            tenant["workspace_ids"][0],
            conversation_id,
            run_id,
            content,
            state,
            created_at,
        ],
    )
    return draft_id


async def seed_three_pending_one_sent(
    pool: AsyncConnectionPool, tenant: dict[str, Any]
) -> None:
    agent_id, version_id = await seed_agent(pool, tenant)
    conversation_id = await seed_conversation(pool, tenant)
    for index, created_at in enumerate(
        (
            "2026-12-01T10:00:00Z",
            "2026-12-01T11:00:00Z",
            "2026-12-01T12:00:00Z",
        )
    ):
        run_id = await seed_run(
            pool,
            tenant,
            agent_id=agent_id,
            version_id=version_id,
            conversation_id=conversation_id,
        )
        await seed_draft(
            pool,
            tenant,
            run_id=run_id,
            conversation_id=conversation_id,
            state="pending",
            created_at=created_at,
            content=f"建议回复 {index}",
        )
    sent_run = await seed_run(
        pool,
        tenant,
        agent_id=agent_id,
        version_id=version_id,
        conversation_id=conversation_id,
    )
    await seed_draft(
        pool,
        tenant,
        run_id=sent_run,
        conversation_id=conversation_id,
        state="sent",
        created_at="2026-12-01T13:00:00Z",
        content="已发送",
    )


async def test_pending_drafts_filter_and_paginate(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Draft Query", suffixes=("a",))
    await seed_three_pending_one_sent(admin_pool, tenant)
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="drafts@test.local"
    )
    path = DRAFTS.format(tenant["workspace_ids"][0])

    first = await db_call(
        "GET", path, headers=auth(token), params={"state": "pending", "limit": 2}
    )

    assert first.status_code == 200
    payload = first.json()["data"]
    assert [item["state"] for item in payload["items"]] == ["pending", "pending"]
    assert payload["next_cursor"]

    second = await db_call(
        "GET",
        path,
        headers=auth(token),
        params={"state": "pending", "limit": 2, "cursor": payload["next_cursor"]},
    )

    assert second.status_code == 200
    items = second.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["content"] == "建议回复 0"
    assert second.json()["data"]["next_cursor"] is None


async def test_workspace_drafts_reject_cross_tenant(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    owner = await create_tenant(admin_pool, "Draft Owner", suffixes=("a",))
    other = await create_tenant(admin_pool, "Draft Other", suffixes=("a",))
    await seed_three_pending_one_sent(admin_pool, owner)
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, other, email="other-drafts@test.local"
    )

    response = await db_call(
        "GET", DRAFTS.format(owner["workspace_ids"][0]), headers=auth(token)
    )

    assert response.status_code == 404


async def test_workspace_drafts_reject_invalid_cursor(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Draft Cursor", suffixes=("a",))
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="cursor-drafts@test.local"
    )

    response = await db_call(
        "GET",
        DRAFTS.format(tenant["workspace_ids"][0]),
        headers=auth(token),
        params={"cursor": "not-a-cursor"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PARAM_INVALID"


async def test_workspace_drafts_empty(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Draft Empty", suffixes=("a",))
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="empty-drafts@test.local"
    )

    response = await db_call(
        "GET", DRAFTS.format(tenant["workspace_ids"][0]), headers=auth(token)
    )

    assert response.status_code == 200
    assert response.json()["data"] == {"items": [], "next_cursor": None}
