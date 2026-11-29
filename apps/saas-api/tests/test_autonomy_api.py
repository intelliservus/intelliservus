from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from psycopg_pool import AsyncConnectionPool
from test_runtime_service import seed_agent, seed_conversation

from saas_api.database.transaction import tenant_context
from saas_api.modules.agent_runtime.drafts import ReplyDraftsRepository
from saas_api.modules.agent_runtime.repositories import AgentRunsRepository
from support import (
    auth,
    create_tenant,
    execute,
    login_tenant_member,
)

pytestmark = pytest.mark.usefixtures("clean_db")

RUN_DRAFT = "/api/v1/agent-runs/{}/draft"
CONVERSATION_DRAFTS = "/api/v1/conversations/{}/drafts"
CONFIRM = "/api/v1/drafts/{}/confirm"


async def _setup(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> tuple[dict[str, Any], str, str]:
    tenant = await create_tenant(admin_pool, "Draft Tenant", suffixes=("a",))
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
        await conn.execute(
            "UPDATE agent.agent_runs SET state = 'succeeded', output_draft = '建议' WHERE id = %s",
            [run_id],
        )
        draft = await ReplyDraftsRepository(conn).create(
            tenant_id=tenant["tenant_id"],
            workspace_id=tenant["workspace_ids"][0],
            conversation_id=conversation_id,
            agent_run_id=run_id,
            content="建议",
            source_autonomy="A1",
            timeout_minutes=30,
        )
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="draft-admin@test.local"
    )
    return tenant, conversation_id, f"{run_id}:{draft.id}:{token}"


async def test_draft_queries_and_blocked_confirm(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, conversation_id, packed = await _setup(db_call, admin_pool, password_hash)
    run_id, draft_id, token = packed.split(":")
    await execute(
        admin_pool, "UPDATE support.conversations SET ai_status = 'human_processing'"
    )

    by_run = await db_call("GET", RUN_DRAFT.format(run_id), headers=auth(token))
    by_conversation = await db_call(
        "GET", CONVERSATION_DRAFTS.format(conversation_id), headers=auth(token)
    )
    confirm = await db_call(
        "POST", CONFIRM.format(draft_id), headers=auth(token), json={}
    )

    assert by_run.status_code == 200
    assert by_run.json()["data"]["state"] == "pending"
    assert by_conversation.status_code == 200
    assert len(by_conversation.json()["data"]) == 1
    assert confirm.status_code == 409


async def test_cross_tenant_draft_access_is_denied(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    _, _, packed = await _setup(db_call, admin_pool, password_hash)
    run_id, _, _ = packed.split(":")
    other = await create_tenant(admin_pool, "Other Draft Tenant", suffixes=("a",))
    other_token = await login_tenant_member(
        db_call, admin_pool, password_hash, other, email="other-draft@test.local"
    )

    response = await db_call("GET", RUN_DRAFT.format(run_id), headers=auth(other_token))

    assert response.status_code in (403, 404)
