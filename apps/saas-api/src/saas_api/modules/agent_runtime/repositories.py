from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import uuid4

from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ...database.repository import Repository


class StaleRunWrite(RuntimeError):
    """写入者的 fencing token 已过期。"""


@dataclass(frozen=True)
class AgentRunRecord:
    id: str
    tenant_id: str
    workspace_id: str
    conversation_id: str
    channel_id: str | None
    input_message_id: str
    agent_id: str
    agent_version_id: str
    state: str
    output_draft: str | None
    error_code: str | None
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    trace_id: str
    context_truncated: bool
    truncated_messages: int
    citations: list[dict[str, Any]]
    retrieval: dict[str, Any]
    tool_calls: list[dict[str, Any]]
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    fencing_token: int = 0
    lease_until: datetime | None = None
    locked_by: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workspaceId": self.workspace_id,
            "conversationId": self.conversation_id,
            "channelId": self.channel_id,
            "inputMessageId": self.input_message_id,
            "agentId": self.agent_id,
            "agentVersionId": self.agent_version_id,
            "state": self.state,
            "outputDraft": self.output_draft,
            "errorCode": self.error_code,
            "model": self.model,
            "inputTokens": self.input_tokens,
            "outputTokens": self.output_tokens,
            "traceId": self.trace_id,
            "contextTruncated": self.context_truncated,
            "truncatedMessages": self.truncated_messages,
            "citations": self.citations,
            "retrieval": self.retrieval,
            "toolCalls": self.tool_calls,
            "startedAt": self.started_at.isoformat() if self.started_at else None,
            "finishedAt": self.finished_at.isoformat() if self.finished_at else None,
            "createdAt": self.created_at.isoformat(),
        }

    def summary_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workspaceId": self.workspace_id,
            "conversationId": self.conversation_id,
            "agentId": self.agent_id,
            "agentVersionId": self.agent_version_id,
            "state": self.state,
            "errorCode": self.error_code,
            "model": self.model,
            "inputTokens": self.input_tokens,
            "outputTokens": self.output_tokens,
            "traceId": self.trace_id,
            "startedAt": self.started_at.isoformat() if self.started_at else None,
            "finishedAt": self.finished_at.isoformat() if self.finished_at else None,
            "createdAt": self.created_at.isoformat(),
        }


class AgentRunsRepository(Repository):
    async def create_if_absent(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        conversation_id: str,
        channel_id: str | None,
        input_message_id: str,
        agent_id: str,
        agent_version_id: str,
        trace_id: str,
    ) -> str | None:
        run_id = str(uuid4())
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO agent.agent_runs
                  (id, tenant_id, workspace_id, conversation_id, channel_id,
                   input_message_id, agent_id, agent_version_id, trace_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (input_message_id, agent_version_id) DO NOTHING
                """,
                [
                    run_id,
                    tenant_id,
                    workspace_id,
                    conversation_id,
                    channel_id,
                    input_message_id,
                    agent_id,
                    agent_version_id,
                    trace_id,
                ],
            )
            return run_id if cur.rowcount == 1 else None

    async def claim(
        self, run_id: str, *, worker_id: str, lease_seconds: int = 60
    ) -> int | None:
        try:
            async with self.conn.transaction():
                async with self.conn.cursor() as cur:
                    await cur.execute(
                        """
                        UPDATE agent.agent_runs
                           SET state = 'running',
                               locked_by = %s,
                               lease_until = now() + (%s || ' seconds')::interval,
                               fencing_token = fencing_token + 1,
                               started_at = COALESCE(started_at, now()),
                               updated_at = now()
                         WHERE id = %s AND state = 'queued'
                        RETURNING fencing_token
                        """,
                        [worker_id, str(lease_seconds), run_id],
                    )
                    row = await cur.fetchone()
        except UniqueViolation:
            return None
        return None if row is None else int(row[0])

    async def renew_lease(
        self, run_id: str, token: int, *, lease_seconds: int = 60
    ) -> bool:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE agent.agent_runs
                   SET lease_until = now() + (%s || ' seconds')::interval,
                       updated_at = now()
                 WHERE id = %s AND fencing_token = %s AND state = 'running'
                """,
                [str(lease_seconds), run_id, token],
            )
            return cur.rowcount == 1

    async def cancel(self, run_id: str) -> bool:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE agent.agent_runs
                   SET state = 'cancelled',
                       fencing_token = fencing_token + 1,
                       finished_at = now(),
                       updated_at = now()
                 WHERE id = %s
                   AND state IN ('queued', 'running', 'awaiting_tool',
                                 'awaiting_confirmation')
                """,
                [run_id],
            )
            return cur.rowcount == 1

    async def reclaim_expired(self) -> int:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE agent.agent_runs
                   SET state = 'failed',
                       error_code = 'RUN_TIMEOUT',
                       fencing_token = fencing_token + 1,
                       finished_at = now(),
                       updated_at = now()
                 WHERE state = 'running'
                   AND (lease_until IS NULL OR lease_until < now())
                """
            )
            return cur.rowcount

    async def mark_succeeded(
        self,
        run_id: str,
        *,
        output_draft: str,
        model: str | None,
        input_tokens: int | None,
        output_tokens: int | None,
        context_truncated: bool,
        truncated_messages: int,
        citations: list[dict[str, Any]],
        retrieval: dict[str, Any],
        token: int,
    ) -> None:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE agent.agent_runs
               SET state = 'succeeded',
                   output_draft = %s,
                   error_code = NULL,
                   model = %s,
                   input_tokens = %s,
                   output_tokens = %s,
                   context_truncated = %s,
                   truncated_messages = %s,
                   citations = %s,
                   retrieval = %s,
                   finished_at = now(),
                   updated_at = now()
             WHERE id = %s AND fencing_token = %s
                """,
                [
                    output_draft,
                    model,
                    input_tokens,
                    output_tokens,
                    context_truncated,
                    truncated_messages,
                    Jsonb(citations),
                    Jsonb(retrieval),
                    run_id,
                    token,
                ],
            )
            await self._expect_updated(cur)

    async def mark_failed(
        self,
        run_id: str,
        *,
        error_code: str,
        context_truncated: bool,
        truncated_messages: int,
        citations: list[dict[str, Any]] | None = None,
        retrieval: dict[str, Any] | None = None,
        token: int,
    ) -> None:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE agent.agent_runs
               SET state = 'failed',
                   output_draft = NULL,
                   error_code = %s,
                   context_truncated = %s,
                   truncated_messages = %s,
                   citations = COALESCE(%s, citations),
                   retrieval = COALESCE(%s, retrieval),
                   finished_at = now(),
                   updated_at = now()
             WHERE id = %s AND fencing_token = %s
                """,
                [
                    error_code,
                    context_truncated,
                    truncated_messages,
                    None if citations is None else Jsonb(citations),
                    None if retrieval is None else Jsonb(retrieval),
                    run_id,
                    token,
                ],
            )
            await self._expect_updated(cur)

    async def set_tool_calls(
        self, run_id: str, summaries: list[dict[str, Any]], *, token: int
    ) -> None:
        async with self.conn.cursor() as cur:
            await cur.execute(
                "UPDATE agent.agent_runs SET tool_calls = %s, updated_at = now() "
                "WHERE id = %s AND fencing_token = %s",
                [Jsonb(summaries), run_id, token],
            )
            await self._expect_updated(cur)

    async def _expect_updated(self, cur: Any) -> None:
        if cur.rowcount == 0:
            raise StaleRunWrite("run fencing token does not match")

    async def cancel_active_for_conversation(self, conversation_id: str) -> int:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE agent.agent_runs
                   SET state = 'cancelled',
                       fencing_token = fencing_token + 1,
                       finished_at = now(), updated_at = now()
                 WHERE conversation_id = %s
                   AND state IN ('queued', 'running', 'awaiting_tool',
                                 'awaiting_confirmation')
                """,
                [conversation_id],
            )
            return cur.rowcount

    async def find_by_input(
        self, input_message_id: str, agent_version_id: str
    ) -> AgentRunRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, conversation_id, channel_id,
                       input_message_id, agent_id, agent_version_id, state,
                       output_draft, error_code, model, input_tokens, output_tokens,
                       trace_id, context_truncated, truncated_messages,
                       citations, retrieval, tool_calls, started_at, finished_at,
                       fencing_token, lease_until, locked_by, created_at
                  FROM agent.agent_runs
                 WHERE input_message_id = %s AND agent_version_id = %s
                """,
                [input_message_id, agent_version_id],
            )
            row = await cur.fetchone()
        return None if row is None else _run(row)

    async def find_by_id(self, run_id: str) -> AgentRunRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, conversation_id, channel_id,
                       input_message_id, agent_id, agent_version_id, state,
                       output_draft, error_code, model, input_tokens, output_tokens,
                       trace_id, context_truncated, truncated_messages,
                       citations, retrieval, tool_calls, started_at, finished_at,
                       fencing_token, lease_until, locked_by, created_at
                  FROM agent.agent_runs WHERE id = %s
                """,
                [run_id],
            )
            row = await cur.fetchone()
        return None if row is None else _run(row)

    async def list_for_workspace(
        self,
        *,
        workspace_id: str,
        limit: int,
        cursor: tuple[datetime, str] | None,
        conversation_id: str | None,
        state: str | None,
    ) -> list[AgentRunRecord]:
        clauses = ["workspace_id = %s"]
        params: list[Any] = [workspace_id]
        if conversation_id is not None:
            clauses.append("conversation_id = %s")
            params.append(conversation_id)
        if state is not None:
            clauses.append("state = %s")
            params.append(state)
        if cursor is not None:
            clauses.append("(created_at, id) < (%s, %s)")
            params.extend(cursor)
        params.append(limit + 1)
        sql = (
            "SELECT id, tenant_id, workspace_id, conversation_id, channel_id, "
            "input_message_id, agent_id, agent_version_id, state, output_draft, "
            "error_code, model, input_tokens, output_tokens, trace_id, "
            "context_truncated, truncated_messages, citations, retrieval, "
            "tool_calls, started_at, finished_at, fencing_token, lease_until, "
            "locked_by, created_at "
            "FROM agent.agent_runs WHERE "
            + " AND ".join(clauses)
            + " ORDER BY created_at DESC, id DESC LIMIT %s"
        )
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(sql, params)
            rows = await cur.fetchall()
        return [_run(row) for row in rows]


def _run(row: dict[str, Any]) -> AgentRunRecord:
    return AgentRunRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        conversation_id=str(row["conversation_id"]),
        channel_id=None if row["channel_id"] is None else str(row["channel_id"]),
        input_message_id=str(row["input_message_id"]),
        agent_id=str(row["agent_id"]),
        agent_version_id=str(row["agent_version_id"]),
        state=str(row["state"]),
        output_draft=row["output_draft"],
        error_code=row["error_code"],
        model=row["model"],
        input_tokens=row["input_tokens"],
        output_tokens=row["output_tokens"],
        trace_id=str(row["trace_id"]),
        context_truncated=bool(row["context_truncated"]),
        truncated_messages=int(row["truncated_messages"]),
        citations=list(row["citations"] or []),
        retrieval=dict(row["retrieval"] or {}),
        tool_calls=list(row["tool_calls"] or []),
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        created_at=row["created_at"],
        fencing_token=int(row["fencing_token"]),
        lease_until=row["lease_until"],
        locked_by=row["locked_by"],
    )
