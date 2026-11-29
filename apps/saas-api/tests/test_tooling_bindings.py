from __future__ import annotations

from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from support import auth, create_tenant, execute, fetch_all, login_tenant_member

pytestmark = pytest.mark.usefixtures("clean_db")

AGENTS_PATH = "/api/v1/workspaces/{}/agents"
AGENT_PATH = "/api/v1/agents/{}"
TOOLS_PATH = "/api/v1/workspaces/{}/tools"
VERSIONS_PATH = "/api/v1/tools/{}/versions"

VERSION_BODY: dict[str, Any] = {
    "method": "GET",
    "url_template": "https://api.example.com/orders/{order_id}",
    "request_schema": {"type": "object", "properties": {"order_id": {"type": "string"}}},
    "response_schema": {"type": "object", "properties": {"id": {"type": "string"}}},
    "response_fields": ["id"],
    "risk_level": "R1",
}


async def _tenant_and_token(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    *,
    name: str = "Bind Tenant",
    email: str = "bind-admin@test.local",
) -> tuple[dict[str, Any], str]:
    tenant = await create_tenant(admin_pool, name, suffixes=("a",))
    token = await login_tenant_member(db_call, admin_pool, password_hash, tenant, email=email)
    return tenant, token


async def _create_agent(db_call: Any, token: str, workspace_id: str) -> str:
    response = await db_call(
        "POST", AGENTS_PATH.format(workspace_id), headers=auth(token), json={"name": "Support"}
    )
    assert response.status_code == 201
    return str(response.json()["data"]["id"])


async def _create_tool_version(db_call: Any, token: str, workspace_id: str) -> str:
    tool = await db_call(
        "POST", TOOLS_PATH.format(workspace_id), headers=auth(token), json={"name": "orders"}
    )
    assert tool.status_code == 201
    version = await db_call(
        "POST",
        VERSIONS_PATH.format(tool.json()["data"]["id"]),
        headers=auth(token),
        json=VERSION_BODY,
    )
    assert version.status_code == 201
    return str(version.json()["data"]["id"])


async def _bind_agent(
    db_call: Any, token: str, agent_id: str, tool_version_ids: list[str]
) -> Any:
    patched = await db_call(
        "PATCH",
        AGENT_PATH.format(agent_id),
        headers=auth(token),
        json={"instructions": "help customers", "tool_version_ids": tool_version_ids},
    )
    assert patched.status_code == 200
    return await db_call("POST", f"{AGENT_PATH.format(agent_id)}/versions", headers=auth(token))


async def test_version_with_bound_tool_records_binding(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token = await _tenant_and_token(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]
    agent_id = await _create_agent(db_call, token, workspace_id)
    version_id = await _create_tool_version(db_call, token, workspace_id)

    created = await _bind_agent(db_call, token, agent_id, [version_id])

    assert created.status_code == 201
    agent_version_id = created.json()["data"]["id"]
    bindings = await fetch_all(
        admin_pool,
        """
        SELECT tool_version_id, risk_level FROM tooling.agent_tool_bindings
         WHERE agent_version_id = %s
        """,
        [agent_version_id],
    )
    assert len(bindings) == 1
    assert str(bindings[0]["tool_version_id"]) == version_id
    assert bindings[0]["risk_level"] == "R1"


async def test_unknown_tool_version_rejects_version(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token = await _tenant_and_token(db_call, admin_pool, password_hash)
    agent_id = await _create_agent(db_call, token, tenant["workspace_ids"][0])

    created = await _bind_agent(
        db_call, token, agent_id, ["22222222-2222-2222-2222-222222222222"]
    )

    assert created.status_code == 400
    assert created.json()["error"]["code"] == "PARAM_INVALID"


async def test_disabled_tool_rejects_version(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token = await _tenant_and_token(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]
    agent_id = await _create_agent(db_call, token, workspace_id)
    version_id = await _create_tool_version(db_call, token, workspace_id)
    await execute(admin_pool, "UPDATE tooling.tools SET status = 'disabled'")

    created = await _bind_agent(db_call, token, agent_id, [version_id])

    assert created.status_code == 400


async def test_cross_tenant_tool_version_rejects_version(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    alpha, alpha_token = await _tenant_and_token(
        db_call, admin_pool, password_hash, name="Alpha", email="alpha-bind@test.local"
    )
    beta, beta_token = await _tenant_and_token(
        db_call, admin_pool, password_hash, name="Beta", email="beta-bind@test.local"
    )
    version_id = await _create_tool_version(
        db_call, alpha_token, alpha["workspace_ids"][0]
    )
    beta_agent = await _create_agent(db_call, beta_token, beta["workspace_ids"][0])

    created = await _bind_agent(db_call, beta_token, beta_agent, [version_id])

    assert created.status_code == 400
    assert created.json()["error"]["code"] == "PARAM_INVALID"


async def test_empty_tool_list_creates_version_without_bindings(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token = await _tenant_and_token(db_call, admin_pool, password_hash)
    agent_id = await _create_agent(db_call, token, tenant["workspace_ids"][0])

    created = await _bind_agent(db_call, token, agent_id, [])

    assert created.status_code == 201
    bindings = await fetch_all(
        admin_pool,
        "SELECT 1 FROM tooling.agent_tool_bindings WHERE agent_version_id = %s",
        [created.json()["data"]["id"]],
    )
    assert bindings == []
