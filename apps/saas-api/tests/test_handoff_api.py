from __future__ import annotations

from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool
from test_runtime_service import seed_conversation

from support import (
    auth,
    create_tenant,
    fetch_one,
    login_tenant_member,
)

pytestmark = pytest.mark.usefixtures("clean_db")

SETTINGS = "/api/v1/workspaces/{}/handoff-settings"
HANDOFF = "/api/v1/conversations/{}/handoff"
HANDOFFS = "/api/v1/workspaces/{}/handoffs"
OFFLINE = "/api/v1/workspaces/{}/offline-messages"
CLAIM = "/api/v1/offline-messages/{}/claim"


async def _setup(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> tuple[dict[str, Any], str, str]:
    tenant = await create_tenant(admin_pool, "Handoff API", suffixes=("a",))
    conversation_id = await seed_conversation(admin_pool, tenant)
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="handoff-admin@test.local"
    )
    return tenant, conversation_id, token


async def test_settings_and_manual_handoff(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, conversation_id, token = await _setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]

    saved = await db_call(
        "PUT",
        SETTINGS.format(workspace_id),
        headers=auth(token),
        json={
            "timezone": "UTC",
            "weekly_hours": {"mon": [["00:00", "23:59"]]},
            "manual_offline": False,
        },
    )
    settings = await db_call(
        "GET", SETTINGS.format(workspace_id), headers=auth(token)
    )
    handoff = await db_call(
        "POST",
        HANDOFF.format(conversation_id),
        headers=auth(token),
        json={"reason": "manual"},
    )
    listed = await db_call("GET", HANDOFFS.format(workspace_id), headers=auth(token))

    assert saved.status_code == 200
    assert settings.json()["data"]["timezone"] == "UTC"
    assert handoff.status_code == 201
    assert handoff.json()["data"]["handoff"]["status"] == "pending"
    assert len(listed.json()["data"]) == 1
    conversation = await fetch_one(
        admin_pool, "SELECT ai_status FROM support.conversations"
    )
    assert conversation == {"ai_status": "pending_handoff"}


async def test_invalid_timezone_is_rejected(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, _, token = await _setup(db_call, admin_pool, password_hash)

    response = await db_call(
        "PUT",
        SETTINGS.format(tenant["workspace_ids"][0]),
        headers=auth(token),
        json={"timezone": "Mars/Olympus", "weekly_hours": {}},
    )

    assert response.status_code == 400


async def test_offline_message_claim_via_api(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, conversation_id, token = await _setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]
    await db_call(
        "PUT",
        SETTINGS.format(workspace_id),
        headers=auth(token),
        json={"manual_offline": True, "timezone": "UTC"},
    )
    await db_call(
        "POST",
        HANDOFF.format(conversation_id),
        headers=auth(token),
        json={"reason": "manual"},
    )

    listed = await db_call("GET", OFFLINE.format(workspace_id), headers=auth(token))
    message_id = listed.json()["data"][0]["id"]
    claimed = await db_call("POST", CLAIM.format(message_id), headers=auth(token))

    assert listed.status_code == 200
    assert claimed.status_code == 200
    assert claimed.json()["data"]["status"] == "claimed"


async def test_cross_tenant_settings_are_denied(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, _, _ = await _setup(db_call, admin_pool, password_hash)
    other = await create_tenant(admin_pool, "Other Handoff", suffixes=("a",))
    other_token = await login_tenant_member(
        db_call, admin_pool, password_hash, other, email="other-handoff@test.local"
    )

    response = await db_call(
        "GET", SETTINGS.format(tenant["workspace_ids"][0]), headers=auth(other_token)
    )

    assert response.status_code in (403, 404)
