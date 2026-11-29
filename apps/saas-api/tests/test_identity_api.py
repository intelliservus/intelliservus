from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.modules.identity import service as identity_service_module
from support import (
    auth,
    create_tenant,
    fetch_all,
    fetch_one,
    insert_returning,
    login_tenant_member,
)

pytestmark = pytest.mark.usefixtures("clean_db")

CONFIG_PATH = "/api/v1/workspaces/{}/identity-config"
LINKS_PATH = "/api/v1/workspaces/{}/identity-links"
LINK_PATH = "/api/v1/workspaces/{}/identity-links/{}"
WIDGET_PATH = "/api/v1/identity/widget/verify"


async def _setup(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    *,
    name: str = "Identity Tenant",
    email: str = "identity-admin@test.local",
) -> tuple[dict[str, Any], str, str]:
    tenant = await create_tenant(admin_pool, name, suffixes=("a",))
    tenant_id = tenant["tenant_id"]
    workspace_id = tenant["workspace_ids"][0]
    channel_id = str(
        await insert_returning(
            admin_pool,
            """
            INSERT INTO support.channels (tenant_id, workspace_id, inbox_id)
            VALUES (%s, %s, '1') RETURNING id
            """,
            [tenant_id, workspace_id],
        )
    )
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email=email
    )
    return tenant, token, channel_id


async def _put_widget_secret(
    db_call: Any, token: str, workspace_id: str, channel_id: str, secret: str
) -> Any:
    return await db_call(
        "PUT",
        CONFIG_PATH.format(workspace_id),
        headers=auth(token),
        json={"widget_secrets": [{"channel_id": channel_id, "secret": secret}]},
    )


def _signature(secret: str, identifier: str, timestamp: int) -> str:
    return hmac.new(
        secret.encode(),
        f"{identifier}.{timestamp}".encode(),
        hashlib.sha256,
    ).hexdigest()


async def test_widget_secret_is_stored_and_masked(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token, channel_id = await _setup(db_call, admin_pool, password_hash)

    response = await _put_widget_secret(
        db_call, token, tenant["workspace_ids"][0], channel_id, "widget-secret"
    )
    config = await db_call(
        "GET", CONFIG_PATH.format(tenant["workspace_ids"][0]), headers=auth(token)
    )

    assert response.status_code == 200
    assert "widget-secret" not in response.text
    assert config.status_code == 200
    assert config.json()["data"]["widgetSecrets"] == [
        {"channelId": channel_id, "configured": True}
    ]
    row = await fetch_one(
        admin_pool,
        "SELECT ciphertext FROM integration.secrets WHERE scope = 'widget_hmac'",
    )
    assert row is not None
    assert b"widget-secret" not in bytes(row["ciphertext"])


async def test_widget_verify_creates_t1_link(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token, channel_id = await _setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]
    await _put_widget_secret(db_call, token, workspace_id, channel_id, "widget-secret")
    timestamp = int(time.time())

    response = await db_call(
        "POST",
        WIDGET_PATH,
        json={
            "workspace_id": workspace_id,
            "channel_id": channel_id,
            "external_contact_id": "contact-9",
            "identifier": "customer-1",
            "timestamp": timestamp,
            "signature": _signature("widget-secret", "customer-1", timestamp),
            "nonce": "nonce-12345678",
        },
    )

    assert response.status_code == 200
    assert response.json()["data"]["trustLevel"] == "T1"
    links = await fetch_all(
        admin_pool, "SELECT source, status FROM identity.contact_identity_links"
    )
    assert links == [{"source": "widget_hmac", "status": "active"}]
    contacts = await fetch_all(
        admin_pool, "SELECT external_contact_id FROM support.support_contacts"
    )
    assert contacts == [{"external_contact_id": "contact-9"}]


async def test_widget_verify_rejects_stale_and_replayed_requests(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token, channel_id = await _setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]
    await _put_widget_secret(db_call, token, workspace_id, channel_id, "widget-secret")
    timestamp = int(time.time())
    body = {
        "workspace_id": workspace_id,
        "channel_id": channel_id,
        "external_contact_id": "contact-9",
        "identifier": "customer-1",
        "timestamp": timestamp,
        "signature": _signature("widget-secret", "customer-1", timestamp),
        "nonce": "nonce-12345678",
    }

    first = await db_call("POST", WIDGET_PATH, json=body)
    replay = await db_call("POST", WIDGET_PATH, json=body)
    stale_body = {
        **body,
        "timestamp": timestamp - 1000,
        "signature": _signature("widget-secret", "customer-1", timestamp - 1000),
        "nonce": "nonce-87654321",
    }
    stale = await db_call("POST", WIDGET_PATH, json=stale_body)

    assert first.status_code == 200
    assert replay.status_code == 403
    assert stale.status_code == 403


async def test_identity_config_validates_jwks_url(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tenant, token, _ = await _setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]

    async def _allow(_url: str) -> None:
        return None

    monkeypatch.setattr(identity_service_module, "_validate_jwks_url", _allow)
    saved = await db_call(
        "PUT",
        CONFIG_PATH.format(workspace_id),
        headers=auth(token),
        json={
            "issuers": [
                {
                    "issuer": "https://issuer.example",
                    "jwks_url": "https://issuer.example/jwks.json",
                }
            ]
        },
    )
    config = await db_call(
        "GET", CONFIG_PATH.format(workspace_id), headers=auth(token)
    )

    assert saved.status_code == 200
    assert config.json()["data"]["issuers"][0]["issuer"] == "https://issuer.example"


async def test_identity_config_rejects_private_jwks_host(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token, _ = await _setup(db_call, admin_pool, password_hash)

    private = await db_call(
        "PUT",
        CONFIG_PATH.format(tenant["workspace_ids"][0]),
        headers=auth(token),
        json={
            "issuers": [
                {"issuer": "https://issuer.example", "jwks_url": "https://127.0.0.1/jwks"}
            ]
        },
    )
    plain_http = await db_call(
        "PUT",
        CONFIG_PATH.format(tenant["workspace_ids"][0]),
        headers=auth(token),
        json={
            "issuers": [
                {
                    "issuer": "https://issuer.example",
                    "jwks_url": "http://issuer.example/jwks.json",
                }
            ]
        },
    )

    assert private.status_code == 400
    assert plain_http.status_code == 400


async def test_identity_permissions_and_tenant_isolation(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant = await create_tenant(admin_pool, "Identity Tenant", suffixes=("a",))
    agent_token = await login_tenant_member(
        db_call,
        admin_pool,
        password_hash,
        tenant,
        email="identity-agent@test.local",
        role="agent",
    )
    other = await create_tenant(admin_pool, "Other Tenant", suffixes=("a",))
    other_token = await login_tenant_member(
        db_call, admin_pool, password_hash, other, email="identity-other@test.local"
    )

    readable = await db_call(
        "GET", CONFIG_PATH.format(tenant["workspace_ids"][0]), headers=auth(agent_token)
    )
    forbidden = await db_call(
        "PUT",
        CONFIG_PATH.format(tenant["workspace_ids"][0]),
        headers=auth(agent_token),
        json={"issuers": []},
    )
    cross = await db_call(
        "GET", CONFIG_PATH.format(tenant["workspace_ids"][0]), headers=auth(other_token)
    )

    assert readable.status_code == 200
    assert forbidden.status_code == 403
    assert cross.status_code in (403, 404)


async def test_identity_links_can_be_revoked(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token, channel_id = await _setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]
    await _put_widget_secret(db_call, token, workspace_id, channel_id, "widget-secret")
    timestamp = int(time.time())
    await db_call(
        "POST",
        WIDGET_PATH,
        json={
            "workspace_id": workspace_id,
            "channel_id": channel_id,
            "external_contact_id": "contact-9",
            "identifier": "customer-1",
            "timestamp": timestamp,
            "signature": _signature("widget-secret", "customer-1", timestamp),
            "nonce": "nonce-12345678",
        },
    )
    link = (await fetch_one(admin_pool, "SELECT id FROM identity.contact_identity_links"))["id"]

    listed = await db_call("GET", LINKS_PATH.format(workspace_id), headers=auth(token))
    revoked = await db_call(
        "DELETE", LINK_PATH.format(workspace_id, link), headers=auth(token)
    )
    links = await fetch_all(admin_pool, "SELECT status FROM identity.contact_identity_links")

    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 1
    assert revoked.status_code == 204
    assert links == [{"status": "revoked"}]


async def test_identity_decisions_are_audited_without_secrets(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> None:
    tenant, token, channel_id = await _setup(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]
    await _put_widget_secret(db_call, token, workspace_id, channel_id, "widget-secret")
    timestamp = int(time.time())
    await db_call(
        "POST",
        WIDGET_PATH,
        json={
            "workspace_id": workspace_id,
            "channel_id": channel_id,
            "external_contact_id": "contact-9",
            "identifier": "customer-1",
            "timestamp": timestamp,
            "signature": _signature("widget-secret", "customer-1", timestamp),
            "nonce": "nonce-12345678",
        },
    )
    await db_call(
        "POST",
        WIDGET_PATH,
        json={
            "workspace_id": workspace_id,
            "channel_id": channel_id,
            "external_contact_id": "contact-9",
            "identifier": "customer-1",
            "timestamp": timestamp,
            "signature": "0" * 64,
            "nonce": "nonce-87654321",
        },
    )

    rows = await fetch_all(
        admin_pool,
        "SELECT decision, action, details::text AS details FROM audit.audit_logs "
        "WHERE action LIKE 'identity.%%' ORDER BY id",
    )
    assert [row["decision"] for row in rows] == ["allow", "deny"]
    combined = " ".join(row["details"] for row in rows)
    assert "widget-secret" not in combined
    assert "nonce-12345678" not in combined
    assert "0" * 64 not in combined
