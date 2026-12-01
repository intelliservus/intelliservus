from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.cursor import decode_cursor, encode_cursor
from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..audit.service import AuditService
from ..auth.principal import AuthenticatedUser
from ..channel_mapping.reply import ReplySender
from ..support_adapter.repositories import MessagesRepository
from ..tenant.repositories import WorkspacesRepository
from .drafts import ReplyDraftRecord, ReplyDraftsRepository
from .repositories import AgentRunsRepository

SEND_BLOCKED_AI_STATUSES = frozenset(
    {
        "pending_handoff",
        "awaiting_human",
        "human_processing",
        "human_closed",
        "resolved",
        "closed",
    }
)


@dataclass(frozen=True)
class ConversationState:
    ai_status: str
    state_version: int
    ai_draft_state: str


class DeliveryRepository:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    async def conversation(self, tenant_id: str, conversation_id: str) -> ConversationState | None:
        async with tenant_context(self._pool, tenant_id) as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    "SELECT ai_status, state_version, ai_draft_state "
                    "FROM support.conversations WHERE id = %s",
                    [conversation_id],
                )
                row = await cur.fetchone()
        if row is None:
            return None
        return ConversationState(
            ai_status=str(row["ai_status"]),
            state_version=int(row["state_version"]),
            ai_draft_state=str(row["ai_draft_state"]),
        )

    async def count_recent_ai_replies(
        self, tenant_id: str, conversation_id: str, window_seconds: int
    ) -> int:
        async with tenant_context(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT count(*) FROM support.messages
                     WHERE conversation_id = %s AND direction = 'outbound'
                       AND is_ai = true
                       AND provider_created_at >= now() - (%s || ' seconds')::interval
                    """,
                    [conversation_id, str(window_seconds)],
                )
                row = await cur.fetchone()
        return 0 if row is None else int(row[0])

    async def mark_ai_replied(
        self, tenant_id: str, conversation_id: str, expected_version: int
    ) -> bool:
        async with tenant_context(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE support.conversations
                       SET ai_status = 'ai_replied',
                           ai_draft_state = 'none',
                           state_version = state_version + 1,
                           updated_at = now()
                     WHERE id = %s AND state_version = %s
                       AND ai_status <> ALL(%s)
                    """,
                    [
                        conversation_id,
                        expected_version,
                        list(SEND_BLOCKED_AI_STATUSES),
                    ],
                )
                return cur.rowcount == 1

    async def mark_error(self, tenant_id: str, conversation_id: str) -> None:
        async with tenant_context(self._pool, tenant_id) as conn:
            await conn.execute(
                """
                UPDATE support.conversations
                   SET ai_status = 'error', state_version = state_version + 1,
                       updated_at = now()
                 WHERE id = %s
                """,
                [conversation_id],
            )


class DraftService:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        reply_sender: ReplySender | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._sender = reply_sender or ReplySender(pool, settings, logger)
        self._delivery = DeliveryRepository(pool)
        self._audit = AuditService(pool, logger)

    # --- 创建与同步 -----------------------------------------------------------

    async def handle_run_success(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        conversation_id: str,
        run_id: str,
        content: str,
        autonomy: str,
        summary: str | None = None,
    ) -> ReplyDraftRecord:
        async with tenant_context(self._pool, tenant_id) as conn:
            draft = await ReplyDraftsRepository(conn).create(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                conversation_id=conversation_id,
                agent_run_id=run_id,
                content=content,
                source_autonomy=autonomy,
                timeout_minutes=self._settings.draft_timeout_minutes,
            )
        if autonomy == "A1":
            note = await self._sender.sync_draft_note(
                tenant_id=tenant_id,
                conversation_id=conversation_id,
                content=_note_content(content, summary),
            )
            if note is not None:
                async with tenant_context(self._pool, tenant_id) as conn:
                    await conn.execute(
                        "UPDATE agent.reply_drafts SET note_external_id = %s, updated_at = now() "
                        "WHERE id = %s",
                        [note, draft.id],
                    )
                    refreshed = await ReplyDraftsRepository(conn).find_by_id(draft.id)
                if refreshed is not None:
                    draft = refreshed
        elif autonomy == "A2":
            await self.send_draft(
                draft=draft,
                tenant_id=tenant_id,
                decided_by=None,
            )
        return draft

    # --- 确认 / 拒绝 ----------------------------------------------------------

    async def confirm(
        self,
        principal: AuthenticatedUser,
        draft_id: str,
        *,
        content: str | None = None,
    ) -> ReplyDraftRecord:
        draft = await self._load(principal, draft_id)
        return await self.send_draft(
            draft=draft,
            tenant_id=draft.tenant_id,
            decided_by=principal.user_id,
            content=content,
        )

    async def reject(
        self, principal: AuthenticatedUser, draft_id: str, reason: str
    ) -> ReplyDraftRecord:
        draft = await self._load(principal, draft_id)
        async with tenant_context(self._pool, draft.tenant_id) as conn:
            updated = await ReplyDraftsRepository(conn).mark(
                draft.id,
                "rejected",
                decided_by=principal.user_id,
                reason=reason,
            )
        if updated is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "draft not found")
        await self._sender.clear_draft_label(
            tenant_id=draft.tenant_id, conversation_id=draft.conversation_id
        )
        await self._audit.record(
            actor_type="user",
            actor_id=principal.user_id,
            action="draft.reject",
            resource_type="reply_draft",
            decision="allow",
            tenant_id=draft.tenant_id,
            details={"draftId": draft.id, "reason": reason},
        )
        return updated

    async def list_for_conversation(
        self, principal: AuthenticatedUser, conversation_id: str
    ) -> list[dict[str, Any]]:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            drafts = await ReplyDraftsRepository(conn).list_for_conversation(
                conversation_id
            )
        return [draft.to_dict() for draft in drafts]

    async def list_for_workspace(
        self,
        principal: AuthenticatedUser,
        workspace_id: str,
        *,
        limit: int,
        cursor: str | None,
        state: str | None,
    ) -> dict[str, Any]:
        if limit < 1 or limit > 100:
            raise AppError(400, "PARAM_INVALID", "limit must be between 1 and 100")
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            workspace = await WorkspacesRepository(conn).find_by_id(workspace_id)
            if workspace is None:
                raise AppError(404, "RESOURCE_NOT_FOUND", "workspace not found")
            rows = await ReplyDraftsRepository(conn).list_for_workspace(
                workspace_id=workspace_id,
                limit=limit,
                cursor=decode_cursor(cursor) if cursor else None,
                state=state,
            )
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            next_cursor = encode_cursor(items[-1].created_at, items[-1].id)
        return {
            "items": [draft.to_dict() for draft in items],
            "next_cursor": next_cursor,
        }

    async def get_for_run(
        self, principal: AuthenticatedUser, run_id: str
    ) -> dict[str, Any] | None:
        scope = None if principal.scope == "platform" else principal.tenant_id
        async with tenant_context(self._pool, scope) as conn:
            draft = await ReplyDraftsRepository(conn).find_by_run(run_id)
        if draft is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "draft not found")
        return draft.to_dict()

    # --- 发送 -----------------------------------------------------------------

    async def send_draft(
        self,
        *,
        draft: ReplyDraftRecord,
        tenant_id: str,
        decided_by: str | None,
        content: str | None = None,
    ) -> ReplyDraftRecord:
        async with tenant_context(self._pool, tenant_id) as conn:
            run = await AgentRunsRepository(conn).find_by_id(draft.agent_run_id)
        if run is None or run.state != "succeeded":
            await self._fail(draft, "RUN_NOT_SENDABLE", retryable=True)
            raise AppError(409, "RESOURCE_CONFLICT", "run is not sendable")

        state = await self._delivery.conversation(tenant_id, draft.conversation_id)
        if state is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "conversation not found")
        if state.ai_status in SEND_BLOCKED_AI_STATUSES:
            await self._fail(draft, "CONVERSATION_NOT_SENDABLE", retryable=False)
            raise AppError(409, "RESOURCE_CONFLICT", "conversation does not accept AI replies")
        recent = await self._delivery.count_recent_ai_replies(
            tenant_id, draft.conversation_id, self._settings.ai_reply_window_seconds
        )
        if recent >= self._settings.ai_reply_limit:
            await self._fail(draft, "AI_REPLY_LIMIT", retryable=False)
            raise AppError(409, "RESOURCE_CONFLICT", "AI reply limit reached")

        async with tenant_context(self._pool, tenant_id) as conn:
            claimed = await ReplyDraftsRepository(conn).claim(
                draft.id, confirmed_content=content
            )
        if claimed is None:
            raise AppError(409, "RESOURCE_CONFLICT", "draft is not pending")
        if not await self._delivery.mark_ai_replied(
            tenant_id, draft.conversation_id, state.state_version
        ):
            async with tenant_context(self._pool, tenant_id) as conn:
                await ReplyDraftsRepository(conn).mark(claimed.id, "pending")
            raise AppError(409, "RESOURCE_CONFLICT", "conversation state changed")

        text = claimed.confirmed_content or claimed.content
        result = await self._sender.send(
            tenant_id=tenant_id,
            conversation_id=draft.conversation_id,
            content=text,
        )
        if not result.ok:
            await self._delivery.mark_error(tenant_id, draft.conversation_id)
            state_name = "pending" if result.retryable else "failed"
            async with tenant_context(self._pool, tenant_id) as conn:
                updated = await ReplyDraftsRepository(conn).mark(
                    claimed.id, state_name, reason=result.error_kind
                )
            await self._audit.record(
                actor_type="system",
                actor_id=None,
                action="draft.send",
                resource_type="reply_draft",
                decision="deny",
                tenant_id=tenant_id,
                details={"draftId": draft.id, "error": result.error_kind},
            )
            raise AppError(
                502 if result.retryable else 503,
                "SYS_DEPENDENCY_UNAVAILABLE",
                "failed to send reply",
            )

        async with tenant_context(self._pool, tenant_id) as conn:
            message_id = await MessagesRepository(conn).record_outbound_ai(
                tenant_id=tenant_id,
                workspace_id=draft.workspace_id,
                conversation_id=draft.conversation_id,
                external_id=(
                    result.external_id
                    or "ai-" + hashlib.sha256(draft.id.encode()).hexdigest()[:24]
                ),
                content_ref="sha256:" + hashlib.sha256(text.encode()).hexdigest()[:32],
                sender_type="user",
            )
            updated = await ReplyDraftsRepository(conn).mark(
                claimed.id,
                "sent",
                decided_by=decided_by,
                sent=True,
                outbound_message_id=message_id,
            )
        await self._sender.clear_draft_label(
            tenant_id=tenant_id, conversation_id=draft.conversation_id
        )
        await self._audit.record(
            actor_type="user" if decided_by else "system",
            actor_id=decided_by,
            action="draft.send",
            resource_type="reply_draft",
            decision="allow",
            tenant_id=tenant_id,
            details={"draftId": draft.id, "messageId": message_id},
        )
        assert updated is not None
        return updated

    async def _fail(self, draft: ReplyDraftRecord, reason: str, *, retryable: bool) -> None:
        async with tenant_context(self._pool, draft.tenant_id) as conn:
            await ReplyDraftsRepository(conn).mark(
                draft.id,
                "pending" if retryable else "failed",
                reason=reason,
            )

    async def _load(self, principal: AuthenticatedUser, draft_id: str) -> ReplyDraftRecord:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            draft = await ReplyDraftsRepository(conn).find_by_id(draft_id)
        if draft is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "draft not found")
        return draft


def _note_content(content: str, summary: str | None) -> str:
    if summary:
        return f"{content}\n\n---\n运行摘要：{summary}"
    return content
