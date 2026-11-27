from __future__ import annotations

from typing import Any

from psycopg_pool import AsyncConnectionPool

from saas_api.database.transaction import tenant_context
from saas_api.modules.channel_mapping.repositories import (
    SECRET_SCOPE_WEBHOOK,
    ChannelsRepository,
    MappingsRepository,
    SecretsRepository,
)
from saas_api.modules.channel_mapping.resolver import SqlMappingResolver
from saas_api.modules.support_adapter.mapping import ChannelMapping, Unresolved
from support import create_tenant, execute, fetch_all, fetch_one

# 与 migrations/0007-channel-permissions.sql 的回填语句一致，用于验证存量租户补齐。
PERMISSION_BACKFILL_SQL = """
INSERT INTO iam.role_permissions (role_id, permission_key)
SELECT r.id, p.key
  FROM iam.roles r
  JOIN iam.permissions p
    ON (r.name = 'tenant_admin' AND p.key IN ('channel:read', 'channel:manage'))
    OR (r.name = 'agent' AND p.key = 'channel:read')
ON CONFLICT DO NOTHING
"""


async def test_mapping_is_unique_per_workspace(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Mapping Tenant")
    workspace_id = tenant["workspace_ids"][0]

    async with app_pool.connection() as conn:
        async with conn.transaction():
            repo = MappingsRepository(conn)
            first = await repo.create(
                tenant_id=tenant["tenant_id"], workspace_id=workspace_id
            )
            second = await repo.create(
                tenant_id=tenant["tenant_id"], workspace_id=workspace_id
            )

    assert first == second
    count = await fetch_one(admin_pool, "SELECT count(*) AS total FROM support.chatwoot_mappings")
    assert count == {"total": 1}


async def test_channel_is_unique_per_workspace_and_inbox(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Channel Tenant")
    workspace_id = tenant["workspace_ids"][0]

    async with app_pool.connection() as conn:
        async with conn.transaction():
            repo = ChannelsRepository(conn)
            first = await repo.create(
                tenant_id=tenant["tenant_id"],
                workspace_id=workspace_id,
                inbox_id="1",
                display_name="Support",
            )
            second = await repo.create(
                tenant_id=tenant["tenant_id"],
                workspace_id=workspace_id,
                inbox_id="1",
                display_name="Support",
            )

    assert first is not None
    assert second is None


async def test_secret_upsert_rotates_previous_value(
    app_pool: AsyncConnectionPool, clean_db: None
) -> None:
    async with app_pool.connection() as conn:
        async with conn.transaction():
            repo = SecretsRepository(conn)
            await repo.upsert(
                scope=SECRET_SCOPE_WEBHOOK, ref_key="1", ciphertext=b"v1", key_version=1
            )
            await repo.upsert(
                scope=SECRET_SCOPE_WEBHOOK, ref_key="1", ciphertext=b"v2", key_version=1
            )

        record = await SecretsRepository(conn).get(SECRET_SCOPE_WEBHOOK, "1")

    assert record is not None
    assert record.ciphertext == b"v2"
    assert record.previous_ciphertext == b"v1"


async def test_mappings_are_tenant_isolated(
    raw_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    first = await create_tenant(admin_pool, "Tenant One", suffixes=("a",))
    second = await create_tenant(admin_pool, "Tenant Two", suffixes=("a",))
    async with admin_pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO support.chatwoot_mappings (tenant_id, workspace_id, account_id, status)
            VALUES (%s, %s, 'acc-1', 'active'), (%s, %s, 'acc-2', 'active')
            """,
            [
                first["tenant_id"],
                first["workspace_ids"][0],
                second["tenant_id"],
                second["workspace_ids"][0],
            ],
        )

    async with tenant_context(raw_pool, first["tenant_id"]) as conn:
        visible = await MappingsRepository(conn).find_by_account("acc-2")
        own = await MappingsRepository(conn).find_by_account("acc-1")

    assert visible is None
    assert own is not None
    assert own.tenant_id == first["tenant_id"]


async def test_permission_backfill_restores_channel_permissions_to_existing_roles(
    admin_pool: AsyncConnectionPool, password_hash: str, clean_db: None
) -> None:
    tenant = await create_tenant(admin_pool, "Legacy Tenant")
    roles = [tenant["admin_role_id"], tenant["agent_role_id"]]

    await execute(
        admin_pool,
        "DELETE FROM iam.role_permissions WHERE permission_key LIKE 'channel:%%' "
        "AND role_id = ANY(%s::uuid[])",
        [roles],
    )
    await execute(admin_pool, PERMISSION_BACKFILL_SQL)

    rows: list[dict[str, Any]] = await fetch_all(
        admin_pool,
        """
        SELECT r.name, p.permission_key
          FROM iam.role_permissions p
          JOIN iam.roles r ON r.id = p.role_id
         WHERE p.permission_key LIKE 'channel:%%'
         ORDER BY r.name, p.permission_key
        """,
    )
    assert rows == [
        {"name": "agent", "permission_key": "channel:read"},
        {"name": "tenant_admin", "permission_key": "channel:manage"},
        {"name": "tenant_admin", "permission_key": "channel:read"},
    ]


async def seed_active_mapping(
    admin_pool: AsyncConnectionPool, tenant: dict[str, Any]
) -> None:
    workspace_id = tenant["workspace_ids"][0]
    await execute(
        admin_pool,
        """
        INSERT INTO support.chatwoot_mappings
          (tenant_id, workspace_id, account_id, status, provisioning_step)
        VALUES (%s, %s, '200', 'active', 'done')
        """,
        [tenant["tenant_id"], workspace_id],
    )
    await execute(
        admin_pool,
        """
        INSERT INTO support.channels (tenant_id, workspace_id, inbox_id, display_name)
        VALUES (%s, %s, '9', 'Support')
        """,
        [tenant["tenant_id"], workspace_id],
    )


async def test_resolver_matches_inbox_to_channel(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Resolver Tenant", suffixes=("a",))
    await seed_active_mapping(admin_pool, tenant)

    async with app_pool.connection() as conn:
        result = await SqlMappingResolver().resolve(
            conn, provider="chatwoot", account_id="200", inbox_id="9"
        )

    assert isinstance(result, ChannelMapping)
    assert result.tenant_id == tenant["tenant_id"]
    assert result.workspace_id == tenant["workspace_ids"][0]
    assert result.channel_id is not None


async def test_resolver_rejects_unmapped_inbox(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Unmapped Inbox", suffixes=("a",))
    await seed_active_mapping(admin_pool, tenant)

    async with app_pool.connection() as conn:
        result = await SqlMappingResolver().resolve(
            conn, provider="chatwoot", account_id="200", inbox_id="77"
        )

    assert result == Unresolved("inbox_not_mapped")


async def test_resolver_uses_account_only_without_inbox(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Account Only", suffixes=("a",))
    await seed_active_mapping(admin_pool, tenant)

    async with app_pool.connection() as conn:
        result = await SqlMappingResolver().resolve(
            conn, provider="chatwoot", account_id="200", inbox_id=None
        )

    assert isinstance(result, ChannelMapping)
    assert result.tenant_id == tenant["tenant_id"]
    assert result.channel_id is None


async def test_resolver_reports_unmapped_account(
    app_pool: AsyncConnectionPool, clean_db: None
) -> None:
    async with app_pool.connection() as conn:
        result = await SqlMappingResolver().resolve(
            conn, provider="chatwoot", account_id="999", inbox_id=None
        )

    assert result == Unresolved("account_not_mapped")
