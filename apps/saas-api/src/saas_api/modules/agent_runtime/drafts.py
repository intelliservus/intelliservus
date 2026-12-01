from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from psycopg import AsyncConnection
from psycopg.rows import dict_row

from ...database.repository import Repository

DRAFT_COLUMNS = (
    "id, tenant_id, workspace_id, conversation_id, agent_run_id, content, "
    "confirmed_content, state, source_autonomy, note_external_id, decided_by, "
    "decided_at, reason, created_at, expires_at, sent_at, outbound_message_id"
)


@dataclass(frozen=True)
class ReplyDraftRecord:
    id: str
    tenant_id: str
    workspace_id: str
    conversation_id: str
    agent_run_id: str
    content: str
    confirmed_content: str | None
    state: str
    source_autonomy: str
    note_external_id: str | None
    decided_by: str | None
    decided_at: datetime | None
    reason: str | None
    created_at: datetime
    expires_at: datetime
    sent_at: datetime | None
    outbound_message_id: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "agentRunId": self.agent_run_id,
            "conversationId": self.conversation_id,
            "content": self.content,
            "confirmedContent": self.confirmed_content,
            "state": self.state,
            "sourceAutonomy": self.source_autonomy,
            "decidedBy": self.decided_by,
            "decidedAt": None if self.decided_at is None else self.decided_at.isoformat(),
            "reason": self.reason,
            "createdAt": self.created_at.isoformat(),
            "expiresAt": self.expires_at.isoformat(),
            "sentAt": None if self.sent_at is None else self.sent_at.isoformat(),
            "outboundMessageId": self.outbound_message_id,
        }


def _draft(row: dict[str, Any]) -> ReplyDraftRecord:
    return ReplyDraftRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        conversation_id=str(row["conversation_id"]),
        agent_run_id=str(row["agent_run_id"]),
        content=str(row["content"]),
        confirmed_content=row["confirmed_content"],
        state=str(row["state"]),
        source_autonomy=str(row["source_autonomy"]),
        note_external_id=row["note_external_id"],
        decided_by=None if row["decided_by"] is None else str(row["decided_by"]),
        decided_at=row["decided_at"],
        reason=row["reason"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
        sent_at=row["sent_at"],
        outbound_message_id=(
            None if row["outbound_message_id"] is None else str(row["outbound_message_id"])
        ),
    )


class ReplyDraftsRepository(Repository):
    async def create(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        conversation_id: str,
        agent_run_id: str,
        content: str,
        source_autonomy: str,
        timeout_minutes: int,
    ) -> ReplyDraftRecord:
        draft_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"""
                INSERT INTO agent.reply_drafts
                  (id, tenant_id, workspace_id, conversation_id, agent_run_id,
                   content, source_autonomy, expires_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, now() + (%s || ' minutes')::interval)
                ON CONFLICT (agent_run_id) DO NOTHING
                RETURNING {DRAFT_COLUMNS}
                """,
                [
                    draft_id,
                    tenant_id,
                    workspace_id,
                    conversation_id,
                    agent_run_id,
                    content,
                    source_autonomy,
                    str(timeout_minutes),
                ],
            )
            row = await cur.fetchone()
        if row is None:
            existing = await self.find_by_run(agent_run_id)
            if existing is None:
                raise RuntimeError("draft insert returned no row")
            return existing
        return _draft(row)

    async def find_by_run(self, agent_run_id: str) -> ReplyDraftRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {DRAFT_COLUMNS} FROM agent.reply_drafts WHERE agent_run_id = %s",
                [agent_run_id],
            )
            row = await cur.fetchone()
        return None if row is None else _draft(row)

    async def find_by_id(self, draft_id: str) -> ReplyDraftRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {DRAFT_COLUMNS} FROM agent.reply_drafts WHERE id = %s",
                [draft_id],
            )
            row = await cur.fetchone()
        return None if row is None else _draft(row)

    async def list_for_conversation(self, conversation_id: str) -> list[ReplyDraftRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"SELECT {DRAFT_COLUMNS} FROM agent.reply_drafts "
                "WHERE conversation_id = %s ORDER BY created_at DESC LIMIT 50",
                [conversation_id],
            )
            rows = await cur.fetchall()
        return [_draft(row) for row in rows]

    async def list_for_workspace(
        self,
        *,
        workspace_id: str,
        limit: int,
        cursor: tuple[datetime, str] | None,
        state: str | None,
    ) -> list[ReplyDraftRecord]:
        clauses = ["workspace_id = %s"]
        params: list[Any] = [workspace_id]
        if state is not None:
            clauses.append("state = %s")
            params.append(state)
        if cursor is not None:
            clauses.append("(created_at, id) < (%s, %s)")
            params.extend(cursor)
        params.append(limit + 1)
        sql = (
            f"SELECT {DRAFT_COLUMNS} FROM agent.reply_drafts WHERE "
            + " AND ".join(clauses)
            + " ORDER BY created_at DESC, id DESC LIMIT %s"
        )
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(sql, params)
            rows = await cur.fetchall()
        return [_draft(row) for row in rows]

    async def claim(
        self, draft_id: str, *, confirmed_content: str | None
    ) -> ReplyDraftRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"""
                UPDATE agent.reply_drafts
                   SET state = 'sending',
                       confirmed_content = COALESCE(%s, confirmed_content),
                       updated_at = now()
                 WHERE id = %s
                   AND state = 'pending'
                   AND expires_at > now()
                RETURNING {DRAFT_COLUMNS}
                """,
                [confirmed_content, draft_id],
            )
            row = await cur.fetchone()
        return None if row is None else _draft(row)

    async def mark(
        self,
        draft_id: str,
        state: str,
        *,
        decided_by: str | None = None,
        reason: str | None = None,
        sent: bool = False,
        outbound_message_id: str | None = None,
    ) -> ReplyDraftRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"""
                UPDATE agent.reply_drafts
                   SET state = %s,
                       decided_by = COALESCE(%s, decided_by),
                       decided_at = CASE
                         WHEN %s IN ('rejected', 'sent') THEN now()
                         ELSE decided_at
                       END,
                       reason = COALESCE(%s, reason),
                       sent_at = CASE WHEN %s THEN now() ELSE sent_at END,
                       outbound_message_id = COALESCE(%s, outbound_message_id),
                       updated_at = now()
                 WHERE id = %s
                RETURNING {DRAFT_COLUMNS}
                """,
                [state, decided_by, state, reason, sent, outbound_message_id, draft_id],
            )
            row = await cur.fetchone()
        return None if row is None else _draft(row)

    async def mark_adopted(self, conversation_id: str) -> int:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE agent.reply_drafts
                   SET state = 'adopted_manually', updated_at = now()
                 WHERE conversation_id = %s AND state = 'pending'
                """,
                [conversation_id],
            )
            return cur.rowcount

    async def expire_stale(self, conversation_id: str | None = None) -> int:
        async with self.conn.cursor() as cur:
            if conversation_id is None:
                await cur.execute(
                    """
                    UPDATE agent.reply_drafts SET state = 'expired', updated_at = now()
                     WHERE state = 'pending' AND expires_at <= now()
                    """
                )
            else:
                await cur.execute(
                    """
                    UPDATE agent.reply_drafts SET state = 'expired', updated_at = now()
                     WHERE conversation_id = %s AND state = 'pending'
                       AND expires_at <= now()
                    """,
                    [conversation_id],
                )
            return cur.rowcount


async def mark_adopted(conn: AsyncConnection[Any], conversation_id: str) -> int:
    """供 support_adapter 在人工出站消息事务内调用（模块内写表）。"""
    return await ReplyDraftsRepository(conn).mark_adopted(conversation_id)


def expiry_from(minutes: int) -> datetime:
    return datetime.now().astimezone() + timedelta(minutes=minutes)
