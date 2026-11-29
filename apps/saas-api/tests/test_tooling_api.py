from __future__ import annotations

from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from support import auth, create_tenant, login_tenant_member

pytestmark = pytest.mark.usefixtures("clean_db")

TOOLS_PATH = "/api/v1/workspaces/{}/tools"
VERSIONS_PATH = "/api/v1/tools/{}/versions"

VERSION_BODY: dict[str, Any] = {
    "method": "GET",
    "url_template": "https://api.example.com/orders/{order_id}",
    "request_schema": {
        "type": "object",
        "properties": {"order_id": {"type": "string"}},
        "required": ["order_id"],
        "additionalProperties": False,
    },
    "response_schema": {
        "type": "object",
        "properties": {"id": {"type": "string"}, "status": {"type": "string"}},
    },
    "response_fields": ["id", "status"],
    "risk_level": "R1",
    "timeout_ms": 15000,
}


async def setup(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    *,
    name: str = "Tool Tenant",
    email: str = "tool-admin@test.local",
) -> tuple[dict[str, Any], str]:
    tenant = await create_tenant(admin_pool, name, suffixes=("a", "b"))
    token = await login_tenant_member(db_call, admin_pool, password_hash, tenant, email=email)
    return tenant, token


async def create_tool(db_call: Any, token: str, workspace_id: str, name: str = "orders") -> Any:
    return await db_call(
        "POST", TOOLS_PATH.format(workspace_id), headers=auth(token), json={"name": name}
    )


async def test_create_and_list_tools(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token = await setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]

    created = await create_tool(db_call, token, workspace_id)
    listed = await db_call("GET", TOOLS_PATH.format(workspace_id), headers=auth(token))

    assert created.status_code == 201
    assert created.json()["data"]["status"] == "active"
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()["data"]] == ["orders"]


async def test_duplicate_tool_name_is_conflict(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token = await setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]

    first = await create_tool(db_call, token, workspace_id)
    second = await create_tool(db_call, token, workspace_id)

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "RESOURCE_CONFLICT"


async def test_create_version_and_reject_invalid_definitions(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token = await setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]
    tool_id = (await create_tool(db_call, token, workspace_id)).json()["data"]["id"]

    created = await db_call(
        "POST", VERSIONS_PATH.format(tool_id), headers=auth(token), json=VERSION_BODY
    )
    remote_ref = await db_call(
        "POST",
        VERSIONS_PATH.format(tool_id),
        headers=auth(token),
        json={
            **VERSION_BODY,
            "request_schema": {
                "type": "object",
                "properties": {"x": {"$ref": "https://example.com/s.json"}},
            },
        },
    )
    bad_host = await db_call(
        "POST",
        VERSIONS_PATH.format(tool_id),
        headers=auth(token),
        json={**VERSION_BODY, "url_template": "https://{host}/orders"},
    )
    bad_retry = await db_call(
        "POST",
        VERSIONS_PATH.format(tool_id),
        headers=auth(token),
        json={**VERSION_BODY, "retry_policy": {"max_attempts": 9}},
    )

    assert created.status_code == 201
    payload = created.json()["data"]
    assert payload["versionNo"] == 1
    assert payload["checksum"].startswith("sha256:")
    assert remote_ref.status_code == 400
    assert bad_host.status_code == 400
    assert bad_retry.status_code == 400


async def test_cross_tenant_tool_access_is_denied(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    alpha, alpha_token = await setup(
        db_call, admin_pool, password_hash, name="Alpha", email="alpha@test.local"
    )
    beta, beta_token = await setup(
        db_call, admin_pool, password_hash, name="Beta", email="beta@test.local"
    )
    tool_id = (
        await create_tool(db_call, alpha_token, alpha["workspace_ids"][0])
    ).json()["data"]["id"]

    response = await db_call(
        "POST",
        VERSIONS_PATH.format(tool_id),
        headers=auth(beta_token),
        json=VERSION_BODY,
    )
    listing = await db_call(
        "GET", TOOLS_PATH.format(alpha["workspace_ids"][0]), headers=auth(beta_token)
    )

    assert response.status_code in (403, 404)
    assert listing.status_code in (403, 404)
    assert beta["workspace_ids"]


async def test_agent_role_cannot_manage_tools(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant = await create_tenant(admin_pool, "Tool Tenant", suffixes=("a",))
    agent_token = await login_tenant_member(
        db_call,
        admin_pool,
        password_hash,
        tenant,
        email="tool-agent@test.local",
        role="agent",
    )
    workspace_id = tenant["workspace_ids"][0]

    forbidden = await create_tool(db_call, agent_token, workspace_id)
    readable = await db_call("GET", TOOLS_PATH.format(workspace_id), headers=auth(agent_token))

    assert forbidden.status_code == 403
    assert readable.status_code == 200


async def test_ownership_requires_resource_param_in_schema(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token = await setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]
    tool_id = (await create_tool(db_call, token, workspace_id)).json()["data"]["id"]

    bound = await db_call(
        "POST",
        VERSIONS_PATH.format(tool_id),
        headers=auth(token),
        json={
            **VERSION_BODY,
            "ownership_required": True,
            "resource_param": "order_id",
        },
    )
    missing = await db_call(
        "POST",
        VERSIONS_PATH.format(tool_id),
        headers=auth(token),
        json={**VERSION_BODY, "ownership_required": True},
    )
    unknown = await db_call(
        "POST",
        VERSIONS_PATH.format(tool_id),
        headers=auth(token),
        json={
            **VERSION_BODY,
            "ownership_required": True,
            "resource_param": "missing_field",
        },
    )

    assert bound.status_code == 201
    assert bound.json()["data"]["ownershipRequired"] is True
    assert bound.json()["data"]["resourceParam"] == "order_id"
    assert missing.status_code == 400
    assert unknown.status_code == 400
