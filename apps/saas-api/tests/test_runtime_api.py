from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from psycopg_pool import AsyncConnectionPool

from support import auth, create_tenant, execute, login_tenant_member

PATH = "/api/v1/agent-runs/{}"


async def seed_run(
    admin_pool: AsyncConnectionPool, tenant: dict[str, Any]
) -> str:
    agent_id = str(uuid4())
    version_id = str(uuid4())
    run_id = str(uuid4())
    async with admin_pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO agent.agents (id, tenant_id, workspace_id, name, status)
            VALUES (%s, %s, %s, 'Support', 'active')
            """,
            [agent_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
        )
        await conn.execute(
            """
            INSERT INTO agent.agent_versions
              (id, agent_id, tenant_id, workspace_id, version_no, snapshot_json, checksum)
            VALUES (%s, %s, %s, %s, 1, '{}'::jsonb, 'sha256:seed')
            """,
            [version_id, agent_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
        )
    await execute(
        admin_pool,
        """
        INSERT INTO agent.agent_runs
          (id, tenant_id, workspace_id, conversation_id, input_message_id,
           agent_id, agent_version_id, state, output_draft, model, trace_id,
           citations, retrieval)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'succeeded', '建议回复', 'fake', 'trace-1',
                %s::jsonb, %s::jsonb)
        """,
        [
            run_id,
            tenant["tenant_id"],
            tenant["workspace_ids"][0],
            str(uuid4()),
            str(uuid4()),
            agent_id,
            version_id,
            json.dumps(
                [
                    {
                        "index": 1,
                        "chunkId": str(uuid4()),
                        "documentVersionId": str(uuid4()),
                        "headingPath": "Section",
                        "pageNo": 1,
                        "snippet": "片段",
                        "score": 0.5,
                    }
                ]
            ),
            json.dumps({"empty": False, "vectorCandidates": 3}),
        ],
    )
    return run_id


async def test_get_run_returns_detail(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Run Tenant", suffixes=("a",))
    run_id = await seed_run(admin_pool, tenant)
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="run@test.local"
    )

    response = await db_call("GET", PATH.format(run_id), headers=auth(token))

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["state"] == "succeeded"
    assert data["outputDraft"] == "建议回复"
    assert data["traceId"] == "trace-1"
    assert len(data["citations"]) == 1
    assert data["citations"][0]["headingPath"] == "Section"
    assert data["retrieval"]["empty"] is False


async def test_agent_role_can_read_runs(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Agent Read Tenant", suffixes=("a",))
    run_id = await seed_run(admin_pool, tenant)
    token = await login_tenant_member(
        db_call,
        admin_pool,
        password_hash,
        tenant,
        email="agent-run@test.local",
        role="agent",
    )

    response = await db_call("GET", PATH.format(run_id), headers=auth(token))

    assert response.status_code == 200


async def test_cross_tenant_run_is_not_found(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    owner = await create_tenant(admin_pool, "Run Owner", suffixes=("a",))
    other = await create_tenant(admin_pool, "Run Other", suffixes=("a",))
    run_id = await seed_run(admin_pool, owner)
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, other, email="other-run@test.local"
    )

    response = await db_call("GET", PATH.format(run_id), headers=auth(token))

    assert response.status_code == 404


async def test_requires_authentication(db_call: Any, clean_db: None) -> None:
    response = await db_call("GET", PATH.format(uuid4()))

    assert response.status_code == 401


async def test_cancel_run_endpoint(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:

    from support import fetch_one

    tenant = await create_tenant(admin_pool, "Cancel Tenant", suffixes=("a",))
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="cancel-admin@test.local"
    )
    agent_id = str(uuid4())
    version_id = str(uuid4())
    run_id = str(uuid4())
    await execute(
        admin_pool,
        "INSERT INTO agent.agents (id, tenant_id, workspace_id, name, status) "
        "VALUES (%s, %s, %s, 'Support', 'active')",
        [agent_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    await execute(
        admin_pool,
        """
        INSERT INTO agent.agent_versions
          (id, agent_id, tenant_id, workspace_id, version_no, snapshot_json, checksum)
        VALUES (%s, %s, %s, %s, 1, '{}'::jsonb, 'sha256:seed')
        """,
        [version_id, agent_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    await execute(
        admin_pool,
        """
        INSERT INTO agent.agent_runs
          (id, tenant_id, workspace_id, conversation_id, input_message_id,
           agent_id, agent_version_id, state, trace_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'queued', 'trace-1')
        """,
        [
            run_id,
            tenant["tenant_id"],
            tenant["workspace_ids"][0],
            str(uuid4()),
            str(uuid4()),
            agent_id,
            version_id,
        ],
    )

    first = await db_call(
        "POST", f"{PATH.format(run_id)}/cancel", headers=auth(token)
    )
    second = await db_call(
        "POST", f"{PATH.format(run_id)}/cancel", headers=auth(token)
    )

    assert first.status_code == 204
    assert second.status_code == 409
    row = await fetch_one(admin_pool, "SELECT state FROM agent.agent_runs")
    assert row == {"state": "cancelled"}
