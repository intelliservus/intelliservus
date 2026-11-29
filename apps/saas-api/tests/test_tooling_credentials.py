from __future__ import annotations

from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from support import auth, create_tenant, fetch_one, login_tenant_member

pytestmark = pytest.mark.usefixtures("clean_db")

TOOLS_PATH = "/api/v1/workspaces/{}/tools"
CREDENTIALS_PATH = "/api/v1/tools/{}/credentials"
CREDENTIAL_PATH = "/api/v1/tools/{}/credentials/{}"
SECRET = "credential-value-1234"


async def _setup(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    *,
    name: str = "Credential Tenant",
    email: str = "cred-admin@test.local",
) -> tuple[dict[str, Any], str, str]:
    tenant = await create_tenant(admin_pool, name, suffixes=("a",))
    token = await login_tenant_member(db_call, admin_pool, password_hash, tenant, email=email)
    tool = await db_call(
        "POST",
        TOOLS_PATH.format(tenant["workspace_ids"][0]),
        headers=auth(token),
        json={"name": "orders"},
    )
    assert tool.status_code == 201
    return tenant, token, str(tool.json()["data"]["id"])

async def _create_credential(db_call: Any, token: str, tool_id: str) -> Any:
    return await db_call(
        "POST",
        CREDENTIALS_PATH.format(tool_id),
        headers=auth(token),
        json={
            "secret": SECRET,
            "allowed_host": "api.example.com",
        },
    )


async def test_credential_is_stored_encrypted_and_masked(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    _, token, tool_id = await _setup(db_call, admin_pool, password_hash)

    response = await _create_credential(db_call, token, tool_id)

    assert response.status_code == 201
    payload = response.json()["data"]
    assert payload["mask"] == "****1234"
    assert SECRET not in response.text
    row = await fetch_one(
        admin_pool,
        "SELECT ciphertext FROM tooling.tool_credentials WHERE id = %s",
        [payload["id"]],
    )
    assert row is not None
    assert SECRET.encode() not in bytes(row["ciphertext"])


async def test_new_credential_rotates_previous(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant = await create_tenant(admin_pool, "Credential Tenant", suffixes=("a",))
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="cred-rotate@test.local"
    )
    tool = await db_call(
        "POST",
        TOOLS_PATH.format(tenant["workspace_ids"][0]),
        headers=auth(token),
        json={"name": "orders"},
    )
    tool_id = tool.json()["data"]["id"]

    first = (await _create_credential(db_call, token, tool_id)).json()["data"]
    second = (await _create_credential(db_call, token, tool_id)).json()["data"]
    listed = await db_call(
        "GET", CREDENTIALS_PATH.format(tool_id), headers=auth(token)
    )

    statuses = {item["id"]: item["status"] for item in listed.json()["data"]}
    assert statuses[first["id"]] == "rotating"
    assert statuses[second["id"]] == "active"
    assert second["rotatedFrom"] == first["id"]


async def test_revoke_credential(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant = await create_tenant(admin_pool, "Credential Tenant", suffixes=("a",))
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="cred-revoke@test.local"
    )
    tool = await db_call(
        "POST",
        TOOLS_PATH.format(tenant["workspace_ids"][0]),
        headers=auth(token),
        json={"name": "orders"},
    )
    tool_id = tool.json()["data"]["id"]
    credential = (await _create_credential(db_call, token, tool_id)).json()["data"]

    revoked = await db_call(
        "DELETE", CREDENTIAL_PATH.format(tool_id, credential["id"]), headers=auth(token)
    )
    row = await fetch_one(
        admin_pool,
        "SELECT status, revoked_at FROM tooling.tool_credentials WHERE id = %s",
        [credential["id"]],
    )

    assert revoked.status_code == 204
    assert row is not None
    assert row["status"] == "revoked"
    assert row["revoked_at"] is not None


async def test_cross_tenant_credential_access_is_denied(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    alpha = await create_tenant(admin_pool, "Alpha", suffixes=("a",))
    beta = await create_tenant(admin_pool, "Beta", suffixes=("a",))
    alpha_token = await login_tenant_member(
        db_call, admin_pool, password_hash, alpha, email="alpha-cred@test.local"
    )
    beta_token = await login_tenant_member(
        db_call, admin_pool, password_hash, beta, email="beta-cred@test.local"
    )
    tool = await db_call(
        "POST",
        TOOLS_PATH.format(alpha["workspace_ids"][0]),
        headers=auth(alpha_token),
        json={"name": "orders"},
    )
    tool_id = tool.json()["data"]["id"]
    credential = (
        await _create_credential(db_call, alpha_token, tool_id)
    ).json()["data"]

    created = await _create_credential(db_call, beta_token, tool_id)
    revoked = await db_call(
        "DELETE", CREDENTIAL_PATH.format(tool_id, credential["id"]), headers=auth(beta_token)
    )

    assert created.status_code in (403, 404)
    assert revoked.status_code in (403, 404)
