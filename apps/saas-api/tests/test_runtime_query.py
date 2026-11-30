from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from psycopg_pool import AsyncConnectionPool

from support import auth, create_tenant, execute, login_tenant_member

RUNS = "/api/v1/workspaces/{}/agent-runs"


async def seed_agent(pool: AsyncConnectionPool, tenant: dict[str, Any]) -> tuple[str, str]:
    agent_id = str(uuid4())
    version_id = str(uuid4())
    await execute(
        pool,
        "INSERT INTO agent.agents (id, tenant_id, workspace_id, name, status) "
        "VALUES (%s, %s, %s, 'Query Agent', 'active')",
        [agent_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    await execute(
        pool,
        "INSERT INTO agent.agent_versions "
        "(id, agent_id, tenant_id, workspace_id, version_no, snapshot_json, checksum) "
        "VALUES (%s, %s, %s, %s, 1, '{}'::jsonb, 'sha256:q')",
        [version_id, agent_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    return agent_id, version_id


async def seed_run(
    pool: AsyncConnectionPool,
    tenant: dict[str, Any],
    *,
    agent_id: str,
    version_id: str,
    state: str,
    created_at: str,
    conversation_id: str | None = None,
) -> str:
    run_id = str(uuid4())
    await execute(
        pool,
        """
        INSERT INTO agent.agent_runs
          (id, tenant_id, workspace_id, conversation_id, input_message_id,
           agent_id, agent_version_id, state, trace_id, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        [
            run_id,
            tenant["tenant_id"],
            tenant["workspace_ids"][0],
            conversation_id or str(uuid4()),
            str(uuid4()),
            agent_id,
            version_id,
            state,
            "trace-" + run_id[:8],
            created_at,
        ],
    )
    return run_id


async def test_run_list_paginates_and_filters(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Run Query", suffixes=("a",))
    agent_id, version_id = await seed_agent(admin_pool, tenant)
    await seed_run(
        admin_pool,
        tenant,
        agent_id=agent_id,
        version_id=version_id,
        state="succeeded",
        created_at="2026-11-30T10:00:00Z",
    )
    await seed_run(
        admin_pool,
        tenant,
        agent_id=agent_id,
        version_id=version_id,
        state="failed",
        created_at="2026-11-30T11:00:00Z",
    )
    await seed_run(
        admin_pool,
        tenant,
        agent_id=agent_id,
        version_id=version_id,
        state="succeeded",
        created_at="2026-11-30T12:00:00Z",
    )
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="runs@test.local"
    )
    path = RUNS.format(tenant["workspace_ids"][0])

    first = await db_call("GET", path, headers=auth(token), params={"limit": 2})

    assert first.status_code == 200
    payload = first.json()["data"]
    assert len(payload["items"]) == 2
    assert payload["next_cursor"]

    second = await db_call(
        "GET",
        path,
        headers=auth(token),
        params={"limit": 2, "cursor": payload["next_cursor"]},
    )
    assert second.status_code == 200
    assert len(second.json()["data"]["items"]) == 1
    assert second.json()["data"]["next_cursor"] is None

    filtered = await db_call(
        "GET", path, headers=auth(token), params={"state": "failed"}
    )
    assert filtered.status_code == 200
    assert [item["state"] for item in filtered.json()["data"]["items"]] == ["failed"]


async def test_run_list_rejects_cross_tenant_workspace(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    owner = await create_tenant(admin_pool, "Run Owner Q", suffixes=("a",))
    other = await create_tenant(admin_pool, "Run Other Q", suffixes=("a",))
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, other, email="other-q@test.local"
    )

    response = await db_call(
        "GET", RUNS.format(owner["workspace_ids"][0]), headers=auth(token)
    )

    assert response.status_code == 404


async def test_invalid_cursor_is_rejected(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Run Cursor", suffixes=("a",))
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="cursor-q@test.local"
    )

    response = await db_call(
        "GET",
        RUNS.format(tenant["workspace_ids"][0]),
        headers=auth(token),
        params={"cursor": "not-a-cursor"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PARAM_INVALID"


async def seed_tool_with_executions(
    pool: AsyncConnectionPool, tenant: dict[str, Any]
) -> tuple[str, str]:
    tool_id = str(uuid4())
    version_id = str(uuid4())
    await execute(
        pool,
        "INSERT INTO tooling.tools (id, tenant_id, workspace_id, name) "
        "VALUES (%s, %s, %s, 'query-tool')",
        [tool_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    await execute(
        pool,
        """
        INSERT INTO tooling.tool_versions
          (id, tool_id, tenant_id, workspace_id, version_no, method,
           url_template, request_schema, response_schema, risk_level, checksum)
        VALUES (%s, %s, %s, %s, 1, 'GET', 'https://api.example.com/x',
                '{}'::jsonb, '{}'::jsonb, 'R1', 'sha256:tq')
        """,
        [version_id, tool_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    for state, created_at in (
        ("SUCCEEDED", "2026-11-30T10:00:00Z"),
        ("FAILED", "2026-11-30T11:00:00Z"),
        ("SUCCEEDED", "2026-11-30T12:00:00Z"),
    ):
        await execute(
            pool,
            """
            INSERT INTO tooling.tool_executions
              (id, tenant_id, workspace_id, tool_version_id, idempotency_key,
               state, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            [
                str(uuid4()),
                tenant["tenant_id"],
                tenant["workspace_ids"][0],
                version_id,
                "idem-" + state + created_at,
                state,
                created_at,
            ],
        )
    return tool_id, version_id


async def test_tool_versions_and_executions(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Tool Query", suffixes=("a",))
    tool_id, _ = await seed_tool_with_executions(admin_pool, tenant)
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="tool-q@test.local"
    )

    versions = await db_call(
        "GET", f"/api/v1/tools/{tool_id}/versions", headers=auth(token)
    )
    assert versions.status_code == 200
    assert [item["versionNo"] for item in versions.json()["data"]] == [1]

    first = await db_call(
        "GET",
        f"/api/v1/tools/{tool_id}/executions",
        headers=auth(token),
        params={"limit": 2},
    )
    assert first.status_code == 200
    page = first.json()["data"]
    assert len(page["items"]) == 2
    assert page["next_cursor"]

    second = await db_call(
        "GET",
        f"/api/v1/tools/{tool_id}/executions",
        headers=auth(token),
        params={"limit": 2, "cursor": page["next_cursor"]},
    )
    assert second.status_code == 200
    assert len(second.json()["data"]["items"]) == 1

    filtered = await db_call(
        "GET",
        f"/api/v1/tools/{tool_id}/executions",
        headers=auth(token),
        params={"state": "FAILED"},
    )
    assert [item["state"] for item in filtered.json()["data"]["items"]] == ["FAILED"]


async def test_kb_versions(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "KB Query", suffixes=("a",))
    kb_id = str(uuid4())
    await execute(
        admin_pool,
        "INSERT INTO knowledge.knowledge_bases (id, tenant_id, workspace_id, name) "
        "VALUES (%s, %s, %s, 'query-kb')",
        [kb_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    for version_no in (1, 2):
        await execute(
            admin_pool,
            """
            INSERT INTO knowledge.knowledge_base_versions
              (id, knowledge_base_id, tenant_id, workspace_id, version_no,
               snapshot_json, published_at)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
            """,
            [
                str(uuid4()),
                kb_id,
                tenant["tenant_id"],
                tenant["workspace_ids"][0],
                version_no,
                json.dumps({"documents": []}),
                f"2026-11-30T1{version_no}:00:00Z",
            ],
        )
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="kb-q@test.local"
    )

    response = await db_call(
        "GET", f"/api/v1/kb/{kb_id}/versions", headers=auth(token)
    )

    assert response.status_code == 200
    assert [item["versionNo"] for item in response.json()["data"]] == [1, 2]


async def test_kb_versions_empty(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "KB Empty", suffixes=("a",))
    kb_id = str(uuid4())
    await execute(
        admin_pool,
        "INSERT INTO knowledge.knowledge_bases (id, tenant_id, workspace_id, name) "
        "VALUES (%s, %s, %s, 'empty-kb')",
        [kb_id, tenant["tenant_id"], tenant["workspace_ids"][0]],
    )
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="kb-empty@test.local"
    )

    response = await db_call(
        "GET", f"/api/v1/kb/{kb_id}/versions", headers=auth(token)
    )

    assert response.status_code == 200
    assert response.json()["data"] == []
