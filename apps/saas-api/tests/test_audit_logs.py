from __future__ import annotations

from typing import Any
from uuid import uuid4

from psycopg_pool import AsyncConnectionPool

from support import (
    auth,
    create_tenant,
    create_user,
    execute,
    login_as,
    login_tenant_member,
)

PATH = "/api/v1/audit-logs"


async def seed_log(
    pool: AsyncConnectionPool,
    *,
    tenant_id: str | None,
    action: str,
    decision: str = "allow",
    created_at: str = "2026-11-30T10:00:00+00:00",
) -> None:
    await execute(
        pool,
        """
        INSERT INTO audit.audit_logs
          (actor_type, actor_id, action, resource_type, tenant_id, decision,
           details, created_at)
        VALUES ('user', %s, %s, 'test_resource', %s, %s, '{}'::jsonb, %s)
        """,
        [str(uuid4()), action, tenant_id, decision, created_at],
    )


async def test_tenant_admin_sees_only_own_logs_and_paginates(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Audit Tenant", suffixes=("a",))
    other = await create_tenant(admin_pool, "Audit Other", suffixes=("a",))
    await seed_log(
        admin_pool,
        tenant_id=tenant["tenant_id"],
        action="test.action",
        created_at="2026-11-30T10:00:00+00:00",
    )
    await seed_log(
        admin_pool,
        tenant_id=tenant["tenant_id"],
        action="test.action",
        decision="deny",
        created_at="2026-11-30T11:00:00+00:00",
    )
    await seed_log(
        admin_pool,
        tenant_id=other["tenant_id"],
        action="test.action",
        created_at="2026-11-30T12:00:00+00:00",
    )
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="audit@test.local"
    )

    first = await db_call(
        "GET",
        PATH,
        headers=auth(token),
        params={"limit": 1, "action": "test.action"},
    )

    assert first.status_code == 200
    payload = first.json()["data"]
    assert len(payload["items"]) == 1
    assert payload["items"][0]["decision"] == "deny"
    assert payload["next_cursor"]

    second = await db_call(
        "GET",
        PATH,
        headers=auth(token),
        params={
            "limit": 1,
            "action": "test.action",
            "cursor": payload["next_cursor"],
        },
    )

    assert second.status_code == 200
    second_payload = second.json()["data"]
    assert len(second_payload["items"]) == 1
    assert second_payload["items"][0]["decision"] == "allow"
    assert second_payload["next_cursor"] is None


async def test_platform_admin_sees_all_tenants(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    first = await create_tenant(admin_pool, "Audit Platform A", suffixes=("a",))
    second = await create_tenant(admin_pool, "Audit Platform B", suffixes=("a",))
    await seed_log(
        admin_pool, tenant_id=first["tenant_id"], action="test.platform"
    )
    await seed_log(
        admin_pool, tenant_id=second["tenant_id"], action="test.platform"
    )
    await create_user(
        admin_pool,
        password_hash,
        "audit-platform@test.local",
        platform_admin=True,
    )
    token = await login_as(db_call, "audit-platform@test.local")

    response = await db_call(
        "GET", PATH, headers=auth(token), params={"action": "test.platform"}
    )

    assert response.status_code == 200
    assert len(response.json()["data"]["items"]) == 2


async def test_invalid_cursor_is_rejected(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Audit Cursor", suffixes=("a",))
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="cursor@test.local"
    )

    response = await db_call(
        "GET", PATH, headers=auth(token), params={"cursor": "not-a-cursor"}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PARAM_INVALID"


async def test_audit_logs_requires_authentication(db_call: Any, clean_db: None) -> None:
    response = await db_call("GET", PATH)

    assert response.status_code == 401
