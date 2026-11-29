from __future__ import annotations

import io
import json
from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.common.config import Settings
from saas_api.common.logging import JsonLogger
from saas_api.modules.channel_mapping.chatwoot import ChatwootError
from saas_api.modules.channel_mapping.provisioning import ProvisioningService
from saas_api.modules.channel_mapping.repositories import (
    SECRET_SCOPE_WEBHOOK,
    SecretsRepository,
)
from saas_api.modules.channel_mapping.secrets import SecretStore
from support import create_tenant, fetch_all, fetch_one, insert_returning


class FakeChatwoot:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.fail_step: str | None = None
        self.fail_kind = "transient"
        self.account_counter = 100
        self.webhook_secret = "webhook-secret-1"

    def _maybe_fail(self, step: str) -> None:
        self.calls.append(step)
        if self.fail_step == step:
            raise ChatwootError(self.fail_kind, f"{step} failed")

    async def find_account_by_name(self, name: str) -> dict[str, Any] | None:
        self._maybe_fail("find_account")
        return None

    async def create_account(self, name: str) -> dict[str, Any]:
        self._maybe_fail("create_account")
        self.account_counter += 1
        return {"id": self.account_counter, "name": name}

    async def create_user(self, **kwargs: Any) -> dict[str, Any]:
        self._maybe_fail("create_user")
        return {"id": 7}

    async def add_account_user(self, **kwargs: Any) -> dict[str, Any]:
        self._maybe_fail("add_account_user")
        return {}

    async def issue_user_token(self, user_id: str) -> str:
        self._maybe_fail("issue_user_token")
        return "user-token"

    async def create_inbox(self, **kwargs: Any) -> dict[str, Any]:
        self._maybe_fail("create_inbox")
        return {"id": 55, "hmac_token": "inbox-hmac-token"}

    async def create_webhook(self, **kwargs: Any) -> dict[str, Any]:
        self._maybe_fail("create_webhook")
        return {"id": 77, "secret": self.webhook_secret}

    async def aclose(self) -> None:
        return None


def make_service(
    pool: AsyncConnectionPool, settings: Settings, fake: FakeChatwoot
) -> ProvisioningService:
    return ProvisioningService(
        pool,
        settings,
        JsonLogger("test", io.StringIO()),
        secret_store=SecretStore.from_config(settings.secret_encryption_key),
        client_factory=lambda: fake,  # type: ignore[arg-type,return-value]
    )


async def seed_mapping(
    admin_pool: AsyncConnectionPool,
    *,
    tenant_id: str,
    workspace_id: str,
    step: str = "account",
    account_id: str | None = None,
    state: dict[str, Any] | None = None,
) -> str:
    mapping_id = await insert_returning(
        admin_pool,
        """
        INSERT INTO support.chatwoot_mappings
          (tenant_id, workspace_id, account_id, provisioning_step, provisioning_state)
        VALUES (%s, %s, %s, %s, %s::jsonb) RETURNING id
        """,
        [tenant_id, workspace_id, account_id, step, json.dumps(state or {})],
    )
    return str(mapping_id)


async def test_full_provision_activates_mapping_and_backfills(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Provisioned", suffixes=("a",))
    mapping_id = await seed_mapping(
        admin_pool,
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
    )
    fake = FakeChatwoot()

    mapping = await make_service(app_pool, settings, fake).provision(mapping_id)

    assert mapping.status == "active"
    assert mapping.account_id == "101"
    assert mapping.provisioning_step == "done"
    assert fake.calls == [
        "find_account",
        "create_account",
        "create_user",
        "add_account_user",
        "issue_user_token",
        "create_inbox",
        "create_webhook",
    ]

    channels = await fetch_all(admin_pool, "SELECT inbox_id FROM support.channels")
    assert channels == [{"inbox_id": "55"}]
    outbox = await fetch_all(
        admin_pool, "SELECT event_type FROM integration.outbox_events ORDER BY created_at"
    )
    assert outbox == [{"event_type": "mapping.backfill"}]

    async with app_pool.connection() as conn:
        secret = await SecretsRepository(conn).get(SECRET_SCOPE_WEBHOOK, "101")
    assert secret is not None
    store = SecretStore.from_config(settings.secret_encryption_key)
    assert store is not None
    assert (
        store.decrypt(scope=SECRET_SCOPE_WEBHOOK, ref_key="101", ciphertext=secret.ciphertext)
        == fake.webhook_secret
    )

    channel_id = (await fetch_one(admin_pool, "SELECT id FROM support.channels"))["id"]
    widget = await fetch_one(
        admin_pool,
        "SELECT ciphertext FROM integration.secrets "
        "WHERE scope = 'widget_hmac' AND ref_key = %s",
        [str(channel_id)],
    )
    assert widget is not None
    assert (
        store.decrypt(
            scope="widget_hmac",
            ref_key=str(channel_id),
            ciphertext=bytes(widget["ciphertext"]),
        )
        == "inbox-hmac-token"
    )

    account_token = await fetch_one(
        admin_pool,
        "SELECT ciphertext FROM integration.secrets "
        "WHERE scope = 'chatwoot_account_user' AND ref_key = '101'",
    )
    assert account_token is not None


async def test_resume_from_user_step_reuses_account(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Resumed", suffixes=("a",))
    mapping_id = await seed_mapping(
        admin_pool,
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        step="user",
        account_id="55",
        state={"account_id": "55", "user_id": "7"},
    )
    fake = FakeChatwoot()
    fake.fail_step = "create_account"

    mapping = await make_service(app_pool, settings, fake).provision(mapping_id)

    assert mapping.status == "active"
    assert mapping.account_id == "55"
    assert "create_account" not in fake.calls


@pytest.mark.parametrize(
    ("fail_step", "kind", "status"),
    [
        ("create_inbox", "transient", "sync_failed"),
        ("create_user", "invalid", "sync_failed"),
        ("create_account", "not_found", "unavailable"),
    ],
)
async def test_failure_records_step_and_retry_policy(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
    fail_step: str,
    kind: str,
    status: str,
) -> None:
    tenant = await create_tenant(admin_pool, "Failing", suffixes=("a",))
    mapping_id = await seed_mapping(
        admin_pool,
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
    )
    fake = FakeChatwoot()
    fake.fail_step = fail_step
    fake.fail_kind = kind

    with pytest.raises(ChatwootError):
        await make_service(app_pool, settings, fake).provision(mapping_id)

    row = await fetch_one(
        admin_pool,
        "SELECT status, failed_step, next_retry_at, last_error FROM support.chatwoot_mappings",
    )
    assert row is not None
    assert row["status"] == status
    assert row["failed_step"] == fail_step.replace("create_", "")
    assert row["last_error"]
    assert (row["next_retry_at"] is not None) is (status == "sync_failed")

    retries = await fetch_all(
        admin_pool,
        "SELECT event_type, available_at FROM integration.outbox_events",
    )
    if status == "sync_failed":
        assert [item["event_type"] for item in retries] == ["mapping.provision"]
    else:
        assert retries == []
