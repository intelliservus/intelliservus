from __future__ import annotations

import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..support_adapter.repositories import OutboxRepository
from ..tenant.repositories import WorkspacesRepository
from .chatwoot import ChatwootClient, ChatwootError
from .repositories import (
    SECRET_SCOPE_WEBHOOK,
    ChannelsRepository,
    MappingRecord,
    MappingsRepository,
    SecretsRepository,
)
from .secrets import SecretStore, SecretStoreError
from .token import resolve_platform_token

MAPPING_PROVISION_EVENT = "mapping.provision"
MAPPING_BACKFILL_EVENT = "mapping.backfill"

WEBHOOK_SUBSCRIPTIONS = [
    "conversation_status_changed",
    "conversation_updated",
    "conversation_created",
    "contact_created",
    "contact_updated",
    "message_created",
    "message_updated",
]

# 瞬时失败的退避；永久失败按 24h 重试，等上游修复后自愈。
RETRY_BACKOFF_SECONDS = (60, 300, 900, 3600, 86400)
PERMANENT_RETRY_SECONDS = 86400

ClientFactory = Callable[[], ChatwootClient]


class ProvisioningError(Exception):
    def __init__(self, message: str, *, kind: str = "invalid") -> None:
        super().__init__(message)
        self.kind = kind


class ProvisioningService:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        secret_store: SecretStore | None = None,
        client_factory: ClientFactory | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._secret_store = secret_store
        self._client_factory = client_factory

    async def _build_client(
        self, *, tenant_id: str = "", workspace_id: str = ""
    ) -> ChatwootClient:
        if self._client_factory is not None:
            return self._client_factory()
        token = await resolve_platform_token(
            self._pool, self._secret_store, self._settings
        )
        return ChatwootClient(
            self._settings.chatwoot_base_url,
            token,
            pool=self._pool,
            logger=self._logger,
            tenant_id=tenant_id,
            workspace_id=workspace_id,
        )

    async def provision(
        self,
        mapping_id: str,
        *,
        trace_id: str = "",
        inbox_name: str | None = None,
        display_name: str | None = None,
    ) -> MappingRecord:
        mapping, workspace_name = await self._load(mapping_id)
        if mapping.status == "active":
            return mapping
        if mapping.status == "unavailable":
            return mapping

        state = dict(mapping.provisioning_state)
        account_id = mapping.account_id
        marker = f"[ws:{mapping.workspace_id}]"
        account_name = f"{workspace_name} {marker}"
        step = mapping.provisioning_step

        client = await self._build_client(
            tenant_id=mapping.tenant_id, workspace_id=mapping.workspace_id
        )
        try:
            if step == "account":
                existing = await client.find_account_by_name(account_name)
                account = existing if existing is not None else await client.create_account(
                    account_name
                )
                account_id = str(account["id"])
                state["account_id"] = account_id
                await self._save(mapping_id, "user", account_id=account_id, state=state)
                step = "user"

            if step == "user":
                if not state.get("user_id"):
                    user = await client.create_user(
                        name=f"AI Service {workspace_name}",
                        email=self._service_email(mapping.workspace_id),
                        password=secrets.token_urlsafe(24),
                    )
                    state["user_id"] = str(user["id"])
                    await self._save(mapping_id, "account_user", state=state)
                step = "account_user"

            if step == "account_user":
                await client.add_account_user(
                    account_id=account_id or "",
                    user_id=str(state["user_id"]),
                )
                await self._save(mapping_id, "inbox", state=state)
                step = "inbox"

            token: str | None = None
            widget_secret: str | None = None
            if step in ("inbox", "webhook"):
                token = await client.issue_user_token(str(state["user_id"]))
                if account_id:
                    await self._store_account_token(str(account_id), token)

            if step == "inbox":
                inbox = await client.create_inbox(
                    account_id=account_id or "",
                    name=inbox_name or f"{workspace_name} AI",
                    token=token or "",
                )
                state["inbox_id"] = str(inbox["id"])
                hmac_token = inbox.get("hmac_token")
                if isinstance(hmac_token, str) and hmac_token:
                    widget_secret = hmac_token
                await self._save(mapping_id, "webhook", state=state)
                step = "webhook"

            if step == "webhook":
                webhook = await client.create_webhook(
                    account_id=account_id or "",
                    url=self._settings.chatwoot_webhook_url,
                    subscriptions=WEBHOOK_SUBSCRIPTIONS,
                    token=token or "",
                )
                secret = webhook.get("secret")
                if secret:
                    await self._store_secret(str(account_id), str(secret))
                if webhook.get("id") is not None:
                    state["webhook_id"] = str(webhook["id"])
                await self._save(mapping_id, "done", state=state)
        except ChatwootError as exc:
            await self._record_failure(mapping, step, state, exc.kind, str(exc), trace_id)
            raise
        except SecretStoreError as exc:
            await self._record_failure(
                mapping, step, state, "invalid", "secret store unavailable", trace_id
            )
            raise ProvisioningError(str(exc)) from exc
        finally:
            await client.aclose()

        await self._activate(
            mapping,
            account_id or "",
            state,
            display_name=display_name,
            widget_secret=widget_secret,
        )
        self._logger.info(
            "CHANNEL_PROVISIONED",
            "channel provisioned",
            None,
            mapping_id=mapping.id,
            account_id=account_id,
            inbox_id=state.get("inbox_id"),
        )
        return await self._reload(mapping_id)

    async def _activate(
        self,
        mapping: MappingRecord,
        account_id: str,
        state: dict[str, Any],
        *,
        display_name: str | None = None,
        widget_secret: str | None = None,
    ) -> None:
        async with tenant_context(self._pool, None) as conn:
            mappings = MappingsRepository(conn)
            await mappings.save_step(mapping.id, step="done", state=state)
            await mappings.bind_account(mapping.id, status="active", account_id=account_id)
            if state.get("inbox_id"):
                channels = ChannelsRepository(conn)
                channel_id = await channels.create(
                    tenant_id=mapping.tenant_id,
                    workspace_id=mapping.workspace_id,
                    inbox_id=str(state["inbox_id"]),
                    display_name=display_name or "AI Inbox",
                )
                if channel_id is None:
                    existing = await channels.list_for_workspace(mapping.workspace_id)
                    channel_id = next(
                        (
                            channel.id
                            for channel in existing
                            if channel.inbox_id == str(state["inbox_id"])
                        ),
                        None,
                    )
                if (
                    widget_secret
                    and channel_id
                    and self._secret_store is not None
                ):
                    ciphertext = self._secret_store.encrypt(
                        scope="widget_hmac",
                        ref_key=channel_id,
                        plaintext=widget_secret,
                    )
                    await SecretsRepository(conn).upsert(
                        scope="widget_hmac",
                        ref_key=channel_id,
                        ciphertext=ciphertext,
                        key_version=1,
                    )
            await OutboxRepository(conn).enqueue(
                event_type=MAPPING_BACKFILL_EVENT,
                payload={"account_id": account_id},
                occurred_at=datetime.now(UTC),
                trace_id="",
            )

    async def _record_failure(
        self,
        mapping: MappingRecord,
        step: str,
        state: dict[str, Any],
        kind: str,
        message: str,
        trace_id: str,
    ) -> None:
        failures = int(state.get("failures", 0)) + 1
        state["failures"] = failures
        unavailable = kind in ("not_found", "unauthorized")
        if unavailable:
            status = "unavailable"
            next_retry_at = None
        else:
            status = "sync_failed"
            delay = self._retry_delay(kind, failures)
            next_retry_at = datetime.now(UTC) + timedelta(seconds=delay)

        async with tenant_context(self._pool, None) as conn:
            await MappingsRepository(conn).mark_failed(
                mapping.id,
                status=status,
                failed_step=step,
                error=message[:500],
                next_retry_at=next_retry_at,
                state=state,
            )
            if next_retry_at is not None:
                await OutboxRepository(conn).enqueue(
                    event_type=MAPPING_PROVISION_EVENT,
                    payload={"mapping_id": mapping.id},
                    occurred_at=datetime.now(UTC),
                    trace_id=trace_id,
                    available_at=next_retry_at,
                )
        self._logger.warn(
            "CHANNEL_PROVISION_FAILED",
            "channel provisioning failed",
            None,
            mapping_id=mapping.id,
            step=step,
            kind=kind,
            status=status,
        )

    @staticmethod
    def _retry_delay(kind: str, failures: int) -> int:
        if kind == "transient":
            index = min(failures - 1, len(RETRY_BACKOFF_SECONDS) - 1)
            return RETRY_BACKOFF_SECONDS[index]
        return PERMANENT_RETRY_SECONDS

    def _service_email(self, workspace_id: str) -> str:
        return f"ws-{workspace_id}@{self._settings.chatwoot_service_email_domain}"

    async def _store_account_token(self, account_id: str, token: str) -> None:
        if self._secret_store is None:
            return
        ciphertext = self._secret_store.encrypt(
            scope="chatwoot_account_user", ref_key=account_id, plaintext=token
        )
        async with tenant_context(self._pool, None) as conn:
            await SecretsRepository(conn).upsert(
                scope="chatwoot_account_user",
                ref_key=account_id,
                ciphertext=ciphertext,
                key_version=1,
            )

    async def _store_secret(self, account_id: str, secret: str) -> None:
        if self._secret_store is None:
            raise SecretStoreError("SECRET_ENCRYPTION_KEY is not configured")
        ciphertext = self._secret_store.encrypt(
            scope=SECRET_SCOPE_WEBHOOK, ref_key=account_id, plaintext=secret
        )
        async with tenant_context(self._pool, None) as conn:
            await SecretsRepository(conn).upsert(
                scope=SECRET_SCOPE_WEBHOOK,
                ref_key=account_id,
                ciphertext=ciphertext,
                key_version=1,
            )

    async def _save(
        self,
        mapping_id: str,
        step: str,
        *,
        account_id: str | None = None,
        state: dict[str, Any] | None = None,
    ) -> None:
        async with tenant_context(self._pool, None) as conn:
            await MappingsRepository(conn).save_step(
                mapping_id, step=step, account_id=account_id, state=state
            )

    async def _load(self, mapping_id: str) -> tuple[MappingRecord, str]:
        async with tenant_context(self._pool, None) as conn:
            mapping = await MappingsRepository(conn).find_by_id(mapping_id)
            if mapping is None:
                raise ProvisioningError("mapping not found", kind="permanent")
            workspace = await WorkspacesRepository(conn).find_by_id(mapping.workspace_id)
        if workspace is None:
            raise ProvisioningError("workspace not found", kind="permanent")
        return mapping, workspace.name

    async def _reload(self, mapping_id: str) -> MappingRecord:
        async with tenant_context(self._pool, None) as conn:
            mapping = await MappingsRepository(conn).find_by_id(mapping_id)
        if mapping is None:
            raise ProvisioningError("mapping not found", kind="permanent")
        return mapping
