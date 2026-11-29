from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ...database.repository import Repository

SECRET_SCOPE_WEBHOOK = "chatwoot_webhook"
SECRET_SCOPE_ACCOUNT_USER = "chatwoot_account_user"


@dataclass(frozen=True)
class MappingRecord:
    id: str
    tenant_id: str
    workspace_id: str
    account_id: str | None
    status: str
    provisioning_step: str
    failed_step: str | None
    provisioning_state: dict[str, Any]
    last_error: str | None
    next_retry_at: datetime | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workspaceId": self.workspace_id,
            "accountId": self.account_id,
            "status": self.status,
            "provisioningStep": self.provisioning_step,
            "failedStep": self.failed_step,
            "lastError": self.last_error,
            "nextRetryAt": self.next_retry_at.isoformat() if self.next_retry_at else None,
        }


@dataclass(frozen=True)
class ChannelRecord:
    id: str
    tenant_id: str
    workspace_id: str
    inbox_id: str
    display_name: str | None
    status: str
    default_agent_id: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workspaceId": self.workspace_id,
            "inboxId": self.inbox_id,
            "displayName": self.display_name,
            "status": self.status,
            "defaultAgentId": self.default_agent_id,
        }


@dataclass(frozen=True)
class SecretRecord:
    scope: str
    ref_key: str
    ciphertext: bytes
    previous_ciphertext: bytes | None
    key_version: int


class MappingsRepository(Repository):
    async def find_by_workspace(self, workspace_id: str) -> MappingRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, account_id, status,
                       provisioning_step, failed_step, provisioning_state,
                       last_error, next_retry_at
                  FROM support.chatwoot_mappings
                 WHERE workspace_id = %s
                """,
                [workspace_id],
            )
            row = await cur.fetchone()
        return None if row is None else _mapping(row)

    async def find_by_id(self, mapping_id: str) -> MappingRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, account_id, status,
                       provisioning_step, failed_step, provisioning_state,
                       last_error, next_retry_at
                  FROM support.chatwoot_mappings
                 WHERE id = %s
                """,
                [mapping_id],
            )
            row = await cur.fetchone()
        return None if row is None else _mapping(row)

    async def find_by_account(self, account_id: str) -> MappingRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, account_id, status,
                       provisioning_step, failed_step, provisioning_state,
                       last_error, next_retry_at
                  FROM support.chatwoot_mappings
                 WHERE account_id = %s
                """,
                [account_id],
            )
            row = await cur.fetchone()
        return None if row is None else _mapping(row)

    async def create(self, *, tenant_id: str, workspace_id: str) -> str:
        """插入 provisioning 行；并发重复开通时返回已有的行 ID。"""
        mapping_id = str(uuid4())
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO support.chatwoot_mappings (id, tenant_id, workspace_id)
                VALUES (%s, %s, %s)
                ON CONFLICT (workspace_id) DO NOTHING
                """,
                [mapping_id, tenant_id, workspace_id],
            )
            if cur.rowcount == 1:
                return mapping_id
        existing = await self.find_by_workspace(workspace_id)
        if existing is None:
            raise RuntimeError("mapping conflict without existing row")
        return existing.id

    async def update_progress(
        self,
        mapping_id: str,
        *,
        account_id: str | None = None,
        provisioning_step: str | None = None,
        status: str | None = None,
    ) -> None:
        await self.conn.execute(
            """
            UPDATE support.chatwoot_mappings
               SET account_id = COALESCE(%s, account_id),
                   provisioning_step = COALESCE(%s, provisioning_step),
                   status = COALESCE(%s, status),
                   failed_step = NULL,
                   last_error = NULL,
                   next_retry_at = NULL,
                   updated_at = now()
             WHERE id = %s
            """,
            [account_id, provisioning_step, status, mapping_id],
        )

    async def mark_failed(
        self,
        mapping_id: str,
        *,
        status: str,
        failed_step: str,
        error: str,
        next_retry_at: datetime | None,
        state: dict[str, Any] | None = None,
    ) -> None:
        await self.conn.execute(
            """
            UPDATE support.chatwoot_mappings
               SET status = %s,
                   failed_step = %s,
                   last_error = %s,
                   next_retry_at = %s,
                   provisioning_state = COALESCE(%s, provisioning_state),
                   updated_at = now()
             WHERE id = %s
            """,
            [
                status,
                failed_step,
                error,
                next_retry_at,
                None if state is None else Jsonb(state),
                mapping_id,
            ],
        )

    async def save_step(
        self,
        mapping_id: str,
        *,
        step: str,
        account_id: str | None = None,
        state: dict[str, Any] | None = None,
    ) -> None:
        await self.conn.execute(
            """
            UPDATE support.chatwoot_mappings
               SET provisioning_step = %s,
                   account_id = COALESCE(%s, account_id),
                   provisioning_state = COALESCE(%s, provisioning_state),
                   status = 'provisioning',
                   failed_step = NULL,
                   last_error = NULL,
                   next_retry_at = NULL,
                   updated_at = now()
             WHERE id = %s
            """,
            [
                step,
                account_id,
                None if state is None else Jsonb(state),
                mapping_id,
            ],
        )

    async def bind_account(
        self,
        mapping_id: str,
        *,
        status: str,
        account_id: str | None,
    ) -> None:
        await self.conn.execute(
            """
            UPDATE support.chatwoot_mappings
               SET account_id = %s, status = %s, provisioning_step = 'done',
                   failed_step = NULL, last_error = NULL, next_retry_at = NULL,
                   updated_at = now()
             WHERE id = %s
            """,
            [account_id, status, mapping_id],
        )


class ChannelsRepository(Repository):
    async def list_for_workspace(self, workspace_id: str) -> list[ChannelRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, inbox_id, display_name,
                       status, default_agent_id
                  FROM support.channels
                 WHERE workspace_id = %s
                 ORDER BY inbox_id
                """,
                [workspace_id],
            )
            rows = await cur.fetchall()
        return [_channel(row) for row in rows]

    async def find_by_id(self, channel_id: str) -> ChannelRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, inbox_id, display_name,
                       status, default_agent_id
                  FROM support.channels
                 WHERE id = %s
                """,
                [channel_id],
            )
            row = await cur.fetchone()
        return None if row is None else _channel(row)

    async def create(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        inbox_id: str,
        display_name: str | None,
    ) -> str | None:
        channel_id = str(uuid4())
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO support.channels
                  (id, tenant_id, workspace_id, inbox_id, display_name)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (workspace_id, inbox_id) DO NOTHING
                """,
                [channel_id, tenant_id, workspace_id, inbox_id, display_name],
            )
            return channel_id if cur.rowcount == 1 else None

    async def set_default_agent(
        self, channel_id: str, agent_id: str | None
    ) -> ChannelRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                UPDATE support.channels
                   SET default_agent_id = %s, updated_at = now()
                 WHERE id = %s
                RETURNING id, tenant_id, workspace_id, inbox_id, display_name,
                          status, default_agent_id
                """,
                [agent_id, channel_id],
            )
            row = await cur.fetchone()
        return None if row is None else _channel(row)

    async def update(
        self,
        channel_id: str,
        *,
        display_name: str | None,
        status: str | None,
    ) -> ChannelRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                UPDATE support.channels
                   SET display_name = COALESCE(%s, display_name),
                       status = COALESCE(%s, status),
                       updated_at = now()
                 WHERE id = %s
                RETURNING id, tenant_id, workspace_id, inbox_id, display_name,
                          status, default_agent_id
                """,
                [display_name, status, channel_id],
            )
            row = await cur.fetchone()
        return None if row is None else _channel(row)


class SecretsRepository(Repository):
    async def get(self, scope: str, ref_key: str) -> SecretRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT scope, ref_key, ciphertext, previous_ciphertext, key_version
                  FROM integration.secrets
                 WHERE scope = %s AND ref_key = %s
                """,
                [scope, ref_key],
            )
            row = await cur.fetchone()
        if row is None:
            return None
        return SecretRecord(
            scope=str(row["scope"]),
            ref_key=str(row["ref_key"]),
            ciphertext=bytes(row["ciphertext"]),
            previous_ciphertext=(
                None if row["previous_ciphertext"] is None else bytes(row["previous_ciphertext"])
            ),
            key_version=int(row["key_version"]),
        )

    async def upsert(
        self, *, scope: str, ref_key: str, ciphertext: bytes, key_version: int
    ) -> None:
        await self.conn.execute(
            """
            INSERT INTO integration.secrets (id, scope, ref_key, ciphertext, key_version)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (scope, ref_key) DO UPDATE
               SET previous_ciphertext = integration.secrets.ciphertext,
                   ciphertext = EXCLUDED.ciphertext,
                   key_version = EXCLUDED.key_version,
                   rotated_at = now(),
                   updated_at = now()
            """,
            [str(uuid4()), scope, ref_key, ciphertext, key_version],
        )


def _mapping(row: dict[str, Any]) -> MappingRecord:
    return MappingRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        account_id=None if row["account_id"] is None else str(row["account_id"]),
        status=str(row["status"]),
        provisioning_step=str(row["provisioning_step"]),
        failed_step=None if row["failed_step"] is None else str(row["failed_step"]),
        provisioning_state=dict(row["provisioning_state"] or {}),
        last_error=None if row["last_error"] is None else str(row["last_error"]),
        next_retry_at=row["next_retry_at"],
    )


def _channel(row: dict[str, Any]) -> ChannelRecord:
    return ChannelRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        inbox_id=str(row["inbox_id"]),
        display_name=None if row["display_name"] is None else str(row["display_name"]),
        status=str(row["status"]),
        default_agent_id=(
            None if row["default_agent_id"] is None else str(row["default_agent_id"])
        ),
    )
