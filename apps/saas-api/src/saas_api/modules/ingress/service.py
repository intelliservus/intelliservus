from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, NoReturn

from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...database.transaction import ingress_context, tenant_context
from ..channel_mapping.repositories import SECRET_SCOPE_WEBHOOK, SecretsRepository
from ..channel_mapping.secrets import SecretStore, SecretStoreError
from ..support_adapter.events import delivery_key, project_event, provider_created_at
from ..support_adapter.repositories import (
    OutboxRepository,
    SupportEventsRepository,
    WebhookDeliveriesRepository,
)
from .signature import signature_is_valid

# 接收事务产出的 outbox 事件：只携带引用，避免在队列里复制消息内容。
SUPPORT_EVENT_RECEIVED = "support.event.received"


@dataclass(frozen=True)
class ReceiveResult:
    status: Literal["accepted", "duplicate"]
    event_type: str


class IngressService:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._clock = clock
        self._secret_store = SecretStore.from_config(settings.secret_encryption_key)

    async def receive(
        self, *, raw: bytes, headers: Mapping[str, str], trace_id: str
    ) -> ReceiveResult:
        self._verify_timestamp(headers)
        # 解析只用于取 account id 选择密钥；原始字节仍用于 HMAC 与后续处理。
        payload = self._parse(raw)
        await self._verify_signature(headers, raw, payload)

        event_type = payload.get("event")
        account = payload.get("account")
        if not isinstance(event_type, str) or not event_type:
            raise AppError(400, "PARAM_INVALID", "missing event type")
        if not isinstance(account, dict) or account.get("id") is None:
            raise AppError(400, "PARAM_INVALID", "missing account id")

        key, degraded = delivery_key(headers, payload)
        projected = project_event(payload)

        async with ingress_context(self._pool) as conn:
            delivery_id = await WebhookDeliveriesRepository(conn).insert(
                provider="chatwoot",
                account_id=str(account["id"]),
                delivery_key=key,
                event_type=event_type,
                degraded=degraded,
            )
            if delivery_id is None:
                self._logger.info(
                    "WEBHOOK_DUPLICATE",
                    "duplicate delivery ignored",
                    None,
                    event_type=event_type,
                )
                return ReceiveResult("duplicate", event_type)

            event_id = await SupportEventsRepository(conn).insert(
                delivery_id=delivery_id,
                event_type=event_type,
                payload=projected,
                status="received",
                degraded=degraded,
                trace_id=trace_id,
                provider_created_at=provider_created_at(payload),
            )
            await OutboxRepository(conn).enqueue(
                event_type=SUPPORT_EVENT_RECEIVED,
                payload={"support_event_id": event_id, "delivery_id": delivery_id},
                occurred_at=datetime.now(UTC),
                trace_id=trace_id,
            )

        self._logger.info(
            "WEBHOOK_ACCEPTED",
            "webhook accepted",
            None,
            event_type=event_type,
            account_id=str(account["id"]),
            degraded=degraded,
        )
        return ReceiveResult("accepted", event_type)

    def _verify_timestamp(self, headers: Mapping[str, str]) -> None:
        timestamp = headers.get("x-chatwoot-timestamp")
        if not timestamp:
            self._reject("WEBHOOK_TIMESTAMP_INVALID", "missing X-Chatwoot-Timestamp")
        try:
            sent_at = int(timestamp)
        except ValueError:
            self._reject("WEBHOOK_TIMESTAMP_INVALID", "X-Chatwoot-Timestamp is not an integer")
        if abs(self._clock() - sent_at) > self._settings.webhook_timestamp_tolerance_seconds:
            self._reject("WEBHOOK_TIMESTAMP_INVALID", "timestamp outside tolerance window")

    async def _verify_signature(
        self,
        headers: Mapping[str, str],
        raw: bytes,
        payload: dict[str, Any],
    ) -> None:
        provided = headers.get("x-chatwoot-signature")
        if not provided:
            self._reject("WEBHOOK_SIGNATURE_INVALID", "missing X-Chatwoot-Signature")
        timestamp = headers.get("x-chatwoot-timestamp", "")

        secrets = list(self._settings.webhook_secrets)
        if not signature_is_valid(
            secrets, timestamp=timestamp, body=raw, provided=provided
        ):
            secrets = await self._account_secrets(payload)
            if not signature_is_valid(
                secrets, timestamp=timestamp, body=raw, provided=provided
            ):
                self._reject("WEBHOOK_SIGNATURE_INVALID", "signature mismatch")

    async def _account_secrets(self, payload: dict[str, Any]) -> list[str]:
        account = payload.get("account")
        if not isinstance(account, dict) or account.get("id") is None:
            return []
        if self._secret_store is None:
            return []
        ref_key = str(account["id"])
        async with tenant_context(self._pool, None) as conn:
            record = await SecretsRepository(conn).get(SECRET_SCOPE_WEBHOOK, ref_key)
        if record is None:
            return []
        secrets: list[str] = []
        for ciphertext in (record.ciphertext, record.previous_ciphertext):
            if ciphertext is None:
                continue
            try:
                secrets.append(
                    self._secret_store.decrypt(
                        scope=SECRET_SCOPE_WEBHOOK,
                        ref_key=ref_key,
                        ciphertext=ciphertext,
                    )
                )
            except SecretStoreError:
                continue
        return secrets

    def _parse(self, raw: bytes) -> dict[str, Any]:
        try:
            payload = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise AppError(400, "PARAM_INVALID", "body must be valid JSON") from None
        if not isinstance(payload, dict):
            raise AppError(400, "PARAM_INVALID", "body must be a JSON object")
        return payload

    def _reject(self, code: str, reason: str) -> NoReturn:
        self._logger.warn(code, reason)
        raise AppError(401, code, reason)
