from __future__ import annotations

from typing import Any

from psycopg_pool import AsyncConnectionPool

from support import (
    auth,
    create_tenant,
    create_user,
    fetch_one,
    login_as,
    login_tenant_member,
)

PROVIDERS = "/api/v1/model-providers"
CONFIGS = "/api/v1/model-configs"


async def platform_token(
    db_call: Any, admin_pool: AsyncConnectionPool, password_hash: str
) -> str:
    await create_user(
        admin_pool,
        password_hash,
        "model-platform@test.local",
        platform_admin=True,
    )
    return await login_as(db_call, "model-platform@test.local")


async def test_create_provider_returns_mask_and_encrypts(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    token = await platform_token(db_call, admin_pool, password_hash)

    response = await db_call(
        "POST",
        PROVIDERS,
        headers=auth(token),
        json={
            "name": "anthropic-main",
            "kind": "anthropic",
            "baseUrl": "https://api.anthropic.com",
            "apiKey": "sk-secret-1234",
        },
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["apiKeyMask"] == "****1234"
    assert "sk-secret-1234" not in response.text
    row = await fetch_one(
        admin_pool,
        "SELECT api_key_ciphertext FROM model.providers WHERE name = %s",
        ["anthropic-main"],
    )
    assert row is not None
    assert row["api_key_ciphertext"]
    assert b"sk-secret-1234" not in bytes(row["api_key_ciphertext"])


async def test_duplicate_provider_name_is_conflict(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    token = await platform_token(db_call, admin_pool, password_hash)
    body = {
        "name": "duplicate",
        "kind": "openai",
        "baseUrl": "https://api.openai.com",
        "apiKey": "sk-1",
    }
    assert (await db_call("POST", PROVIDERS, headers=auth(token), json=body)).status_code == 201

    response = await db_call("POST", PROVIDERS, headers=auth(token), json=body)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "RESOURCE_CONFLICT"


async def test_invalid_base_url_is_rejected(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    token = await platform_token(db_call, admin_pool, password_hash)

    response = await db_call(
        "POST",
        PROVIDERS,
        headers=auth(token),
        json={
            "name": "bad",
            "kind": "openai",
            "baseUrl": "ftp://user:pass@example.com",
            "apiKey": "sk-1",
        },
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PARAM_INVALID"


async def test_create_and_list_model_config(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    token = await platform_token(db_call, admin_pool, password_hash)
    provider = await db_call(
        "POST",
        PROVIDERS,
        headers=auth(token),
        json={
            "name": "config-provider",
            "kind": "anthropic",
            "baseUrl": "https://api.anthropic.com",
            "apiKey": "sk-2",
        },
    )
    provider_id = provider.json()["data"]["id"]

    created = await db_call(
        "POST",
        CONFIGS,
        headers=auth(token),
        json={
            "name": "support-default",
            "providerId": provider_id,
            "modelName": "claude-sonnet-5-5",
            "temperature": 0.1,
            "maxTokens": 2048,
        },
    )

    assert created.status_code == 201
    assert created.json()["data"]["providerId"] == provider_id

    listed = await db_call("GET", CONFIGS, headers=auth(token))
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()["data"]] == ["support-default"]


async def test_config_rejects_unknown_provider(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    token = await platform_token(db_call, admin_pool, password_hash)

    response = await db_call(
        "POST",
        CONFIGS,
        headers=auth(token),
        json={
            "name": "orphan",
            "providerId": "00000000-0000-0000-0000-000000000000",
            "modelName": "m",
        },
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PARAM_INVALID"


async def test_tenant_admin_cannot_manage_models(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Model Tenant", suffixes=("a",))
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="model-tenant@test.local"
    )

    response = await db_call("GET", PROVIDERS, headers=auth(token))

    assert response.status_code == 403


async def test_model_endpoints_require_authentication(
    db_call: Any, clean_db: None
) -> None:
    assert (await db_call("GET", PROVIDERS)).status_code == 401
    assert (await db_call("GET", CONFIGS)).status_code == 401
