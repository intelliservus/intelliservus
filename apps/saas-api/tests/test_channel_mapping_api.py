from __future__ import annotations

from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.modules.channel_mapping import service as service_module
from support import (
    add_membership,
    auth,
    create_tenant,
    create_user,
    fetch_all,
    login_as,
)

PATH = "/api/v1/workspaces/{}/channels"


class FakeAccountClient:
    """只实现登记路径需要的账户查询。"""

    def __init__(self, base_url: str, token: str, **_: Any) -> None:
        self.base_url = base_url
        self.token = token

    async def find_account_by_id(self, account_id: str) -> dict[str, Any] | None:
        return {"id": account_id} if account_id == "200" else None

    async def aclose(self) -> None:
        return None


@pytest.fixture
def fake_chatwoot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_module, "ChatwootClient", FakeAccountClient)


async def login_member(
    call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    tenant: dict[str, Any],
    *,
    email: str,
    role: str = "admin",
) -> str:
    user_id = await create_user(admin_pool, password_hash, email)
    await add_membership(
        admin_pool,
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        user_id=user_id,
        role_id=tenant["admin_role_id" if role == "admin" else "agent_role_id"],
    )
    return await login_as(call, email)


async def register(call: Any, token: str, workspace_id: str, body: dict[str, Any]) -> Any:
    return await call("POST", PATH.format(workspace_id), headers=auth(token), json=body)


REGISTER_BODY = {"mode": "register", "account_id": "200", "inbox_id": "9"}


async def test_register_existing_account_creates_mapping_and_channel(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
    fake_chatwoot: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Register Tenant", suffixes=("a",))
    token = await login_member(
        db_call, admin_pool, password_hash, tenant, email="reg@channels.test"
    )

    response = await register(
        db_call,
        token,
        tenant["workspace_ids"][0],
        {**REGISTER_BODY, "display_name": "客服"},
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["mapping"]["status"] == "active"
    assert data["mapping"]["accountId"] == "200"
    assert [channel["inboxId"] for channel in data["channels"]] == ["9"]
    assert data["channels"][0]["displayName"] == "客服"


async def test_register_unknown_account_is_rejected(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
    fake_chatwoot: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Unknown Tenant", suffixes=("a",))
    token = await login_member(
        db_call, admin_pool, password_hash, tenant, email="unknown@channels.test"
    )

    response = await register(
        db_call,
        token,
        tenant["workspace_ids"][0],
        {**REGISTER_BODY, "account_id": "999"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PARAM_INVALID"


async def test_second_channel_for_active_mapping_is_conflict(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
    fake_chatwoot: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Conflict Tenant", suffixes=("a",))
    token = await login_member(
        db_call, admin_pool, password_hash, tenant, email="conflict@channels.test"
    )

    first = await register(db_call, token, tenant["workspace_ids"][0], REGISTER_BODY)
    second = await register(db_call, token, tenant["workspace_ids"][0], REGISTER_BODY)

    assert first.status_code == 201
    assert second.status_code == 409


async def test_agent_cannot_manage_channels_and_deny_is_audited(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
    fake_chatwoot: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Agent Tenant", suffixes=("a",))
    token = await login_member(
        db_call,
        admin_pool,
        password_hash,
        tenant,
        email="agent@channels.test",
        role="agent",
    )

    response = await register(db_call, token, tenant["workspace_ids"][0], REGISTER_BODY)

    assert response.status_code == 403
    denied = await fetch_all(
        admin_pool, "SELECT decision FROM audit.audit_logs WHERE action = 'authorize'"
    )
    assert denied == [{"decision": "deny"}]


async def test_cross_tenant_read_is_rejected(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    owner = await create_tenant(admin_pool, "Owner Tenant", suffixes=("a",))
    other = await create_tenant(admin_pool, "Other Tenant", suffixes=("a",))
    token = await login_member(
        db_call, admin_pool, password_hash, owner, email="owner@channels.test"
    )

    response = await db_call(
        "GET", PATH.format(other["workspace_ids"][0]), headers=auth(token)
    )

    assert response.status_code == 404


async def test_platform_admin_can_read_any_workspace(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Platform Tenant", suffixes=("a",))
    await create_user(
        admin_pool, password_hash, "platform@channels.test", platform_admin=True
    )
    token = await login_as(db_call, "platform@channels.test")

    response = await db_call(
        "GET", PATH.format(tenant["workspace_ids"][0]), headers=auth(token)
    )

    assert response.status_code == 200
    assert response.json()["data"] == {"mapping": None, "channels": []}


async def test_patch_channel_updates_display_name(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
    fake_chatwoot: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Patch Tenant", suffixes=("a",))
    token = await login_member(
        db_call, admin_pool, password_hash, tenant, email="patch@channels.test"
    )
    created = await register(db_call, token, tenant["workspace_ids"][0], REGISTER_BODY)
    channel_id = created.json()["data"]["channels"][0]["id"]

    response = await db_call(
        "PATCH",
        f"/api/v1/channels/{channel_id}",
        headers=auth(token),
        json={"display_name": "售后", "status": "disabled"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["displayName"] == "售后"
    assert response.json()["data"]["status"] == "disabled"


async def publish_agent(call: Any, token: str, workspace_id: str, name: str = "Support") -> str:
    created = await call(
        "POST",
        f"/api/v1/workspaces/{workspace_id}/agents",
        headers=auth(token),
        json={"name": name},
    )
    agent_id = created.json()["data"]["id"]
    await call(
        "PATCH",
        f"/api/v1/agents/{agent_id}",
        headers=auth(token),
        json={"instructions": "你是客服"},
    )
    version = await call(
        "POST", f"/api/v1/agents/{agent_id}/versions", headers=auth(token)
    )
    version_id = version.json()["data"]["id"]
    await call(
        "POST",
        f"/api/v1/agents/{agent_id}/publish",
        headers=auth(token),
        json={"version_id": version_id},
    )
    return str(agent_id)


async def test_channel_binds_published_agent(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
    fake_chatwoot: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Bind Tenant", suffixes=("a",))
    token = await login_member(
        db_call, admin_pool, password_hash, tenant, email="bind@channels.test"
    )
    workspace_id = tenant["workspace_ids"][0]
    created = await register(db_call, token, workspace_id, REGISTER_BODY)
    channel_id = created.json()["data"]["channels"][0]["id"]
    agent_id = await publish_agent(db_call, token, workspace_id)

    response = await db_call(
        "PATCH",
        f"/api/v1/channels/{channel_id}",
        headers=auth(token),
        json={"default_agent_id": agent_id},
    )

    assert response.status_code == 200
    assert response.json()["data"]["defaultAgentId"] == agent_id


async def test_channel_rejects_unpublished_agent(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
    fake_chatwoot: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Unpublished Tenant", suffixes=("a",))
    token = await login_member(
        db_call, admin_pool, password_hash, tenant, email="unpub@channels.test"
    )
    workspace_id = tenant["workspace_ids"][0]
    created = await register(db_call, token, workspace_id, REGISTER_BODY)
    channel_id = created.json()["data"]["channels"][0]["id"]
    agent = await db_call(
        "POST",
        f"/api/v1/workspaces/{workspace_id}/agents",
        headers=auth(token),
        json={"name": "Draft Only"},
    )
    agent_id = agent.json()["data"]["id"]

    response = await db_call(
        "PATCH",
        f"/api/v1/channels/{channel_id}",
        headers=auth(token),
        json={"default_agent_id": agent_id},
    )

    assert response.status_code == 400


async def test_channel_rejects_archived_agent(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
    fake_chatwoot: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Archived Tenant", suffixes=("a",))
    token = await login_member(
        db_call, admin_pool, password_hash, tenant, email="arch@channels.test"
    )
    workspace_id = tenant["workspace_ids"][0]
    created = await register(db_call, token, workspace_id, REGISTER_BODY)
    channel_id = created.json()["data"]["channels"][0]["id"]
    agent_id = await publish_agent(db_call, token, workspace_id)
    await db_call(
        "PATCH",
        f"/api/v1/agents/{agent_id}",
        headers=auth(token),
        json={"status": "archived"},
    )

    response = await db_call(
        "PATCH",
        f"/api/v1/channels/{channel_id}",
        headers=auth(token),
        json={"default_agent_id": agent_id},
    )

    assert response.status_code == 409


async def test_channel_rejects_cross_tenant_agent(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
    fake_chatwoot: None,
) -> None:
    owner = await create_tenant(admin_pool, "Channel Owner", suffixes=("a",))
    other = await create_tenant(admin_pool, "Agent Owner", suffixes=("a",))
    owner_token = await login_member(
        db_call, admin_pool, password_hash, owner, email="co@channels.test"
    )
    other_token = await login_member(
        db_call, admin_pool, password_hash, other, email="ao@channels.test"
    )
    created = await register(db_call, owner_token, owner["workspace_ids"][0], REGISTER_BODY)
    channel_id = created.json()["data"]["channels"][0]["id"]
    foreign_agent = await publish_agent(
        db_call, other_token, other["workspace_ids"][0], "Foreign"
    )

    response = await db_call(
        "PATCH",
        f"/api/v1/channels/{channel_id}",
        headers=auth(owner_token),
        json={"default_agent_id": foreign_agent},
    )

    assert response.status_code == 404
