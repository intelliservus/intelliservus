from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ...database.repository import Repository
from .hours import HandoffSettings


@dataclass(frozen=True)
class HandoffRecord:
    id: str
    tenant_id: str
    workspace_id: str
    conversation_id: str
    reason: str
    status: str
    summary: dict[str, Any]
    requested_by_type: str
    requested_by: str | None
    attempts: int
    last_error: str | None
    created_at: datetime
    synced_at: datetime | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "conversationId": self.conversation_id,
            "reason": self.reason,
            "status": self.status,
            "summary": self.summary,
            "requestedByType": self.requested_by_type,
            "attempts": self.attempts,
            "lastError": self.last_error,
            "createdAt": self.created_at.isoformat(),
            "syncedAt": None if self.synced_at is None else self.synced_at.isoformat(),
        }


@dataclass(frozen=True)
class OfflineMessageRecord:
    id: str
    tenant_id: str
    workspace_id: str
    conversation_id: str
    contact_id: str | None
    content: str
    contact_info: dict[str, Any]
    status: str
    claimed_by: str | None
    created_at: datetime
    expires_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "conversationId": self.conversation_id,
            "content": self.content,
            "contactInfo": self.contact_info,
            "status": self.status,
            "claimedBy": self.claimed_by,
            "createdAt": self.created_at.isoformat(),
            "expiresAt": self.expires_at.isoformat(),
        }


class HandoffSettingsRepository(Repository):
    async def get(self, workspace_id: str) -> HandoffSettings | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT workspace_id, tenant_id, timezone, weekly_hours, holidays,
                       offline_message, expected_reply, manual_offline,
                       recovery_strategy, chatwoot_team_id, chatwoot_assignee_id
                  FROM tenant.workspace_handoff_settings WHERE workspace_id = %s
                """,
                [workspace_id],
            )
            row = await cur.fetchone()
        return None if row is None else _settings(row)

    async def upsert(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        timezone: str,
        weekly_hours: dict[str, Any],
        holidays: list[str],
        offline_message: str | None,
        expected_reply: str | None,
        manual_offline: bool,
        recovery_strategy: str,
        chatwoot_team_id: str | None,
        chatwoot_assignee_id: str | None,
    ) -> HandoffSettings:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO tenant.workspace_handoff_settings
                  (workspace_id, tenant_id, timezone, weekly_hours, holidays,
                   offline_message, expected_reply, manual_offline,
                   recovery_strategy, chatwoot_team_id, chatwoot_assignee_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (workspace_id) DO UPDATE
                   SET timezone = EXCLUDED.timezone,
                       weekly_hours = EXCLUDED.weekly_hours,
                       holidays = EXCLUDED.holidays,
                       offline_message = EXCLUDED.offline_message,
                       expected_reply = EXCLUDED.expected_reply,
                       manual_offline = EXCLUDED.manual_offline,
                       recovery_strategy = EXCLUDED.recovery_strategy,
                       chatwoot_team_id = EXCLUDED.chatwoot_team_id,
                       chatwoot_assignee_id = EXCLUDED.chatwoot_assignee_id,
                       updated_at = now()
                RETURNING workspace_id, tenant_id, timezone, weekly_hours, holidays,
                          offline_message, expected_reply, manual_offline,
                          recovery_strategy, chatwoot_team_id, chatwoot_assignee_id
                """,
                [
                    workspace_id,
                    tenant_id,
                    timezone,
                    Jsonb(weekly_hours),
                    Jsonb(holidays),
                    offline_message,
                    expected_reply,
                    manual_offline,
                    recovery_strategy,
                    chatwoot_team_id,
                    chatwoot_assignee_id,
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("handoff settings upsert returned no row")
        return _settings(row)


class HandoffsRepository(Repository):
    async def create(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        conversation_id: str,
        reason: str,
        summary: dict[str, Any],
        requested_by_type: str,
        requested_by: str | None,
    ) -> HandoffRecord:
        handoff_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO support.handoffs
                  (id, tenant_id, workspace_id, conversation_id, reason, summary,
                   requested_by_type, requested_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, tenant_id, workspace_id, conversation_id, reason, status,
                          summary, requested_by_type, requested_by, attempts,
                          last_error, created_at, synced_at
                """,
                [
                    handoff_id,
                    tenant_id,
                    workspace_id,
                    conversation_id,
                    reason,
                    Jsonb(summary),
                    requested_by_type,
                    requested_by,
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("handoff insert returned no row")
        return _handoff(row)

    async def find_by_id(self, handoff_id: str) -> HandoffRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, conversation_id, reason, status,
                       summary, requested_by_type, requested_by, attempts,
                       last_error, created_at, synced_at
                  FROM support.handoffs WHERE id = %s
                """,
                [handoff_id],
            )
            row = await cur.fetchone()
        return None if row is None else _handoff(row)

    async def find_pending(self, conversation_id: str) -> HandoffRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, conversation_id, reason, status,
                       summary, requested_by_type, requested_by, attempts,
                       last_error, created_at, synced_at
                  FROM support.handoffs
                 WHERE conversation_id = %s AND status = 'pending'
                 ORDER BY created_at DESC LIMIT 1
                """,
                [conversation_id],
            )
            row = await cur.fetchone()
        return None if row is None else _handoff(row)

    async def list_for_workspace(self, workspace_id: str) -> list[HandoffRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, conversation_id, reason, status,
                       summary, requested_by_type, requested_by, attempts,
                       last_error, created_at, synced_at
                  FROM support.handoffs WHERE workspace_id = %s
                 ORDER BY created_at DESC LIMIT 100
                """,
                [workspace_id],
            )
            rows = await cur.fetchall()
        return [_handoff(row) for row in rows]

    async def mark_synced(self, handoff_id: str) -> None:
        await self.conn.execute(
            "UPDATE support.handoffs SET status = 'synced', synced_at = now() "
            "WHERE id = %s",
            [handoff_id],
        )

    async def record_failure(self, handoff_id: str, error: str) -> None:
        await self.conn.execute(
            "UPDATE support.handoffs SET attempts = attempts + 1, last_error = %s "
            "WHERE id = %s",
            [error[:500], handoff_id],
        )


class OfflineMessagesRepository(Repository):
    async def create(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        conversation_id: str,
        contact_id: str | None,
        content: str,
        contact_info: dict[str, Any],
    ) -> OfflineMessageRecord:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO support.offline_messages
                  (id, tenant_id, workspace_id, conversation_id, contact_id,
                   content, contact_info)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id, tenant_id, workspace_id, conversation_id, contact_id,
                          content, contact_info, status, claimed_by, created_at,
                          expires_at
                """,
                [
                    str(uuid4()),
                    tenant_id,
                    workspace_id,
                    conversation_id,
                    contact_id,
                    content[:2000],
                    Jsonb(contact_info),
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("offline message insert returned no row")
        return _offline(row)

    async def list_pending(
        self, workspace_id: str, status: str = "pending"
    ) -> list[OfflineMessageRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, conversation_id, contact_id,
                       content, contact_info, status, claimed_by, created_at, expires_at
                  FROM support.offline_messages
                 WHERE workspace_id = %s AND status = %s AND expires_at > now()
                 ORDER BY created_at
                """,
                [workspace_id, status],
            )
            rows = await cur.fetchall()
        return [_offline(row) for row in rows]

    async def claim(self, message_id: str, claimed_by: str) -> OfflineMessageRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                UPDATE support.offline_messages
                   SET status = 'claimed', claimed_by = %s, claimed_at = now()
                 WHERE id = %s AND status = 'pending' AND expires_at > now()
                RETURNING id, tenant_id, workspace_id, conversation_id, contact_id,
                          content, contact_info, status, claimed_by, created_at,
                          expires_at
                """,
                [claimed_by, message_id],
            )
            row = await cur.fetchone()
        return None if row is None else _offline(row)

    async def close(self, message_id: str) -> bool:
        async with self.conn.cursor() as cur:
            await cur.execute(
                "UPDATE support.offline_messages SET status = 'closed', closed_at = now() "
                "WHERE id = %s AND status IN ('pending', 'claimed')",
                [message_id],
            )
            return cur.rowcount == 1


def _settings(row: dict[str, Any]) -> HandoffSettings:
    return HandoffSettings(
        workspace_id=str(row["workspace_id"]),
        tenant_id=str(row["tenant_id"]),
        timezone=str(row["timezone"]),
        weekly_hours=dict(row["weekly_hours"] or {}),
        holidays=[str(item) for item in row["holidays"] or []],
        offline_message=row["offline_message"],
        expected_reply=row["expected_reply"],
        manual_offline=bool(row["manual_offline"]),
        recovery_strategy=str(row["recovery_strategy"]),
        chatwoot_team_id=row["chatwoot_team_id"],
        chatwoot_assignee_id=row["chatwoot_assignee_id"],
    )


def _handoff(row: dict[str, Any]) -> HandoffRecord:
    return HandoffRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        conversation_id=str(row["conversation_id"]),
        reason=str(row["reason"]),
        status=str(row["status"]),
        summary=dict(row["summary"] or {}),
        requested_by_type=str(row["requested_by_type"]),
        requested_by=None if row["requested_by"] is None else str(row["requested_by"]),
        attempts=int(row["attempts"]),
        last_error=row["last_error"],
        created_at=row["created_at"],
        synced_at=row["synced_at"],
    )


def _offline(row: dict[str, Any]) -> OfflineMessageRecord:
    return OfflineMessageRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        conversation_id=str(row["conversation_id"]),
        contact_id=None if row["contact_id"] is None else str(row["contact_id"]),
        content=str(row["content"]),
        contact_info=dict(row["contact_info"] or {}),
        status=str(row["status"]),
        claimed_by=None if row["claimed_by"] is None else str(row["claimed_by"]),
        created_at=row["created_at"],
        expires_at=row["expires_at"],
    )
