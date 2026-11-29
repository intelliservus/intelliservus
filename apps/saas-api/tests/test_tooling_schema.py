from __future__ import annotations

from typing import Any

import psycopg
import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.database.transaction import tenant_context
from support import create_tenant, fetch_all, insert_returning

pytestmark = pytest.mark.usefixtures("clean_db")


async def _insert_tool(
    admin_pool: AsyncConnectionPool, tenant_id: str, workspace_id: str, name: str = "lookup"
) -> str:
    return str(
        await insert_returning(
            admin_pool,
            """
            INSERT INTO tooling.tools (tenant_id, workspace_id, name)
            VALUES (%s, %s, %s) RETURNING id
            """,
            [tenant_id, workspace_id, name],
        )
    )


async def _insert_version(
    admin_pool: AsyncConnectionPool,
    tenant_id: str,
    workspace_id: str,
    tool_id: str,
) -> str:
    return str(
        await insert_returning(
            admin_pool,
            """
            INSERT INTO tooling.tool_versions
              (tool_id, tenant_id, workspace_id, version_no, method, url_template,
               request_schema, response_schema, risk_level, checksum)
            VALUES (%s, %s, %s, 1, 'GET', 'https://example.com/orders/{id}',
                    '{"type": "object"}', '{"type": "object"}', 'R0', 'sha256:test')
            RETURNING id
            """,
            [tool_id, tenant_id, workspace_id],
        )
    )


async def test_tool_name_is_unique_per_workspace(
    admin_pool: AsyncConnectionPool,
) -> None:
    tenant = await create_tenant(admin_pool, "Tool Tenant", suffixes=("a",))
    workspace_id = tenant["workspace_ids"][0]
    await _insert_tool(admin_pool, tenant["tenant_id"], workspace_id)

    with pytest.raises(psycopg.errors.UniqueViolation):
        await _insert_tool(admin_pool, tenant["tenant_id"], workspace_id)


async def test_tool_version_is_immutable(admin_pool: AsyncConnectionPool) -> None:
    tenant = await create_tenant(admin_pool, "Tool Tenant", suffixes=("a",))
    tool_id = await _insert_tool(admin_pool, tenant["tenant_id"], tenant["workspace_ids"][0])
    version_id = await _insert_version(
        admin_pool, tenant["tenant_id"], tenant["workspace_ids"][0], tool_id
    )

    with pytest.raises(psycopg.Error, match="immutable"):
        async with admin_pool.connection() as conn:
            await conn.execute(
                "UPDATE tooling.tool_versions SET risk_level = 'R3' WHERE id = %s",
                [version_id],
            )
    with pytest.raises(psycopg.Error, match="immutable"):
        async with admin_pool.connection() as conn:
            await conn.execute("DELETE FROM tooling.tool_versions WHERE id = %s", [version_id])


async def test_tooling_rows_are_tenant_isolated(
    admin_pool: AsyncConnectionPool,
    raw_pool: AsyncConnectionPool,
) -> None:
    alpha = await create_tenant(admin_pool, "Alpha", suffixes=("a",))
    beta = await create_tenant(admin_pool, "Beta", suffixes=("a",))
    await _insert_tool(admin_pool, alpha["tenant_id"], alpha["workspace_ids"][0])

    async with tenant_context(raw_pool, alpha["tenant_id"]) as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT count(*) FROM tooling.tools")
            (alpha_count,) = await cur.fetchone()
    async with tenant_context(raw_pool, beta["tenant_id"]) as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT count(*) FROM tooling.tools")
            (beta_count,) = await cur.fetchone()

    assert alpha_count == 1
    assert beta_count == 0


async def test_tool_permissions_are_granted_to_tenant_roles(
    admin_pool: AsyncConnectionPool,
) -> None:
    tenant = await create_tenant(admin_pool, "Tool Tenant", suffixes=("a",))
    rows: list[dict[str, Any]] = await fetch_all(
        admin_pool,
        """
        SELECT r.name AS role, rp.permission_key
          FROM iam.role_permissions rp
          JOIN iam.roles r ON r.id = rp.role_id
         WHERE rp.permission_key LIKE 'tool:%%'
         ORDER BY r.name, rp.permission_key
        """,
    )
    granted = {(row["role"], row["permission_key"]) for row in rows}

    assert tenant["admin_role_id"]
    assert ("tenant_admin", "tool:read") in granted
    assert ("tenant_admin", "tool:manage") in granted
    assert ("agent", "tool:read") in granted
