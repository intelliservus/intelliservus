from __future__ import annotations

from typing import Any

import psycopg
import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.database.transaction import tenant_context
from support import create_tenant, execute, fetch_all, insert_returning

pytestmark = pytest.mark.usefixtures("clean_db")


async def _seed_channel(
    admin_pool: AsyncConnectionPool, tenant: dict[str, Any], inbox: str = "1"
) -> str:
    return str(
        await insert_returning(
            admin_pool,
            """
            INSERT INTO support.channels (tenant_id, workspace_id, inbox_id)
            VALUES (%s, %s, %s) RETURNING id
            """,
            [tenant["tenant_id"], tenant["workspace_ids"][0], inbox],
        )
    )


async def _insert_contact(
    admin_pool: AsyncConnectionPool,
    tenant: dict[str, Any],
    channel_id: str,
    external_id: str = "contact-1",
) -> str:
    return str(
        await insert_returning(
            admin_pool,
            """
            INSERT INTO support.support_contacts
              (tenant_id, workspace_id, channel_id, external_contact_id)
            VALUES (%s, %s, %s, %s) RETURNING id
            """,
            [tenant["tenant_id"], tenant["workspace_ids"][0], channel_id, external_id],
        )
    )


async def test_contact_is_unique_per_channel(
    admin_pool: AsyncConnectionPool,
) -> None:
    tenant = await create_tenant(admin_pool, "Identity Tenant", suffixes=("a",))
    channel_id = await _seed_channel(admin_pool, tenant)
    await _insert_contact(admin_pool, tenant, channel_id)

    with pytest.raises(psycopg.errors.UniqueViolation):
        await _insert_contact(admin_pool, tenant, channel_id)


async def test_identity_rows_are_tenant_isolated(
    admin_pool: AsyncConnectionPool,
    raw_pool: AsyncConnectionPool,
) -> None:
    alpha = await create_tenant(admin_pool, "Alpha", suffixes=("a",))
    beta = await create_tenant(admin_pool, "Beta", suffixes=("a",))
    channel_id = await _seed_channel(admin_pool, alpha)
    await _insert_contact(admin_pool, alpha, channel_id)
    await execute(
        admin_pool,
        """
        INSERT INTO identity.customer_identities
          (tenant_id, workspace_id, customer_id, trust_level)
        VALUES (%s, %s, 'customer-1', 'T2')
        """,
        [alpha["tenant_id"], alpha["workspace_ids"][0]],
    )

    async with tenant_context(raw_pool, alpha["tenant_id"]) as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT count(*) FROM identity.customer_identities")
            (alpha_count,) = await cur.fetchone()
            await cur.execute("SELECT count(*) FROM support.support_contacts")
            (alpha_contacts,) = await cur.fetchone()
    async with tenant_context(raw_pool, beta["tenant_id"]) as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT count(*) FROM identity.customer_identities")
            (beta_count,) = await cur.fetchone()
            await cur.execute("SELECT count(*) FROM support.support_contacts")
            (beta_contacts,) = await cur.fetchone()

    assert alpha_count == 1
    assert beta_count == 0
    assert alpha_contacts == 1
    assert beta_contacts == 0


async def test_trust_config_is_unique_per_workspace_issuer(
    admin_pool: AsyncConnectionPool,
) -> None:
    tenant = await create_tenant(admin_pool, "Identity Tenant", suffixes=("a",))
    values = [tenant["tenant_id"], tenant["workspace_ids"][0]]
    await execute(
        admin_pool,
        """
        INSERT INTO identity.trust_configs (tenant_id, workspace_id, issuer, jwks_url)
        VALUES (%s, %s, 'https://issuer.example', 'https://issuer.example/jwks.json')
        """,
        values,
    )
    with pytest.raises(psycopg.errors.UniqueViolation):
        await execute(
            admin_pool,
            """
            INSERT INTO identity.trust_configs (tenant_id, workspace_id, issuer, jwks_url)
            VALUES (%s, %s, 'https://issuer.example', 'https://issuer.example/other.json')
            """,
            values,
        )


async def test_identity_permissions_are_granted(
    admin_pool: AsyncConnectionPool,
) -> None:
    await create_tenant(admin_pool, "Identity Tenant", suffixes=("a",))
    rows = await fetch_all(
        admin_pool,
        """
        SELECT r.name AS role, rp.permission_key
          FROM iam.role_permissions rp
          JOIN iam.roles r ON r.id = rp.role_id
         WHERE rp.permission_key LIKE 'identity:%%'
         ORDER BY r.name, rp.permission_key
        """,
    )
    granted = {(row["role"], row["permission_key"]) for row in rows}

    assert ("tenant_admin", "identity:read") in granted
    assert ("tenant_admin", "identity:manage") in granted
    assert ("agent", "identity:read") in granted
