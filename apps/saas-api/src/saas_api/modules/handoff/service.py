from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..agent_runtime.repositories import AgentRunsRepository
from ..audit.service import AuditService
from ..auth.principal import AuthenticatedUser
from ..channel_mapping.reply import ReplySender
from ..support_adapter.repositories import (
    ContactRecord,
    ContactsRepository,
    ConversationStatesRepository,
    OutboxEvent,
    OutboxRepository,
)
from ..tenant.repositories import WorkspacesRepository
from .hours import HandoffSettings, is_offline
from .repositories import (
    HandoffRecord,
    HandoffSettingsRepository,
    HandoffsRepository,
    OfflineMessagesRepository,
)

HANDOFF_SYNC_EVENT = "handoff.sync"
HUMAN_STATUSES = frozenset(
    {"pending_handoff", "awaiting_human", "human_processing", "human_closed",
     "resolved", "closed"}
)


class HandoffService:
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
        self._audit = AuditService(pool, logger)

    # --- 设置 -----------------------------------------------------------------

    async def get_settings(self, principal: AuthenticatedUser, workspace_id: str) -> dict[str, Any]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            settings = await HandoffSettingsRepository(conn).get(workspace_id)
        if settings is None:
            return HandoffSettings(
                workspace_id=workspace_id,
                tenant_id=tenant_id,
                timezone="UTC",
                weekly_hours={},
                holidays=[],
                offline_message=None,
                expected_reply=None,
                manual_offline=False,
                recovery_strategy="stay_silent",
                chatwoot_team_id=None,
                chatwoot_assignee_id=None,
            ).to_dict()
        return settings.to_dict()

    async def put_settings(
        self, principal: AuthenticatedUser, workspace_id: str, body: Any
    ) -> dict[str, Any]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        _validate_timezone(body.timezone)
        _validate_weekly_hours(body.weekly_hours)
        async with tenant_context(self._pool, tenant_id) as conn:
            settings = await HandoffSettingsRepository(conn).upsert(
                workspace_id=workspace_id,
                tenant_id=tenant_id,
                timezone=body.timezone,
                weekly_hours=body.weekly_hours,
                holidays=list(body.holidays),
                offline_message=body.offline_message,
                expected_reply=body.expected_reply,
                manual_offline=body.manual_offline,
                recovery_strategy=body.recovery_strategy,
                chatwoot_team_id=body.chatwoot_team_id,
                chatwoot_assignee_id=body.chatwoot_assignee_id,
            )
        return settings.to_dict()

    # --- 接管 -----------------------------------------------------------------

    async def request_for_conversation(
        self,
        principal: AuthenticatedUser,
        conversation_id: str,
        *,
        reason: str,
        summary: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        scope = None if principal.scope == "platform" else principal.tenant_id
        async with tenant_context(self._pool, scope) as conn:
            state = await ConversationStatesRepository(conn).find_state(conversation_id)
        if state is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "conversation not found")
        return await self.request_handoff(
            tenant_id=state.tenant_id,
            workspace_id=state.workspace_id,
            conversation_id=conversation_id,
            reason=reason,
            requested_by_type="user",
            requested_by=principal.user_id,
            summary=summary,
        )

    async def workspace_of_offline(
        self, principal: AuthenticatedUser, message_id: str
    ) -> str:
        scope = None if principal.scope == "platform" else principal.tenant_id
        async with tenant_context(self._pool, scope) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT workspace_id FROM support.offline_messages WHERE id = %s",
                    [message_id],
                )
                row = await cur.fetchone()
        if row is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "offline message not found")
        return str(row[0])

    async def request_handoff(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        conversation_id: str,
        reason: str,
        requested_by_type: str = "system",
        requested_by: str | None = None,
        summary: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        async with tenant_context(self._pool, tenant_id) as conn:
            state = await ConversationStatesRepository(conn).find_state(conversation_id)
            if state is None:
                raise AppError(404, "RESOURCE_NOT_FOUND", "conversation not found")
            last_message = await _last_customer_message(conn, state.external_id)
            contact = (
                None
                if state.contact_id is None
                else await ContactsRepository(conn).find_by_id(state.contact_id)
            )
            settings = await HandoffSettingsRepository(conn).get(workspace_id)
            if state.ai_status in HUMAN_STATUSES:
                existing = await HandoffsRepository(conn).find_pending(conversation_id)
                if existing is not None:
                    return {"handoff": existing.to_dict(), "offlineMessage": None}
                raise AppError(409, "RESOURCE_CONFLICT", "conversation already handed off")
            transitioned = await ConversationStatesRepository(conn).transition_to_handoff(
                conversation_id, state.state_version
            )
            if not transitioned:
                raise AppError(409, "RESOURCE_CONFLICT", "conversation state changed")
            handoff = await HandoffsRepository(conn).create(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                conversation_id=conversation_id,
                reason=reason,
                summary=summary or _summary(last_message, reason),
                requested_by_type=requested_by_type,
                requested_by=requested_by,
            )
            cancelled = await AgentRunsRepository(conn).cancel_active_for_conversation(
                conversation_id
            )
            offline = (
                None
                if settings is None or not is_offline(settings)
                else await OfflineMessagesRepository(conn).create(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    conversation_id=conversation_id,
                    contact_id=state.contact_id,
                    content=last_message or "（无客户消息）",
                    contact_info=_contact_info(contact),
                )
            )
            await OutboxRepository(conn).enqueue(
                event_type=HANDOFF_SYNC_EVENT,
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                payload={"handoff_id": handoff.id},
                occurred_at=datetime.now(UTC),
                trace_id="",
            )
        await self._audit.record(
            actor_type=requested_by_type,
            actor_id=requested_by,
            action="handoff.request",
            resource_type="conversation",
            decision="allow",
            tenant_id=tenant_id,
            details={
                "handoffId": handoff.id,
                "reason": reason,
                "cancelledRuns": cancelled,
            },
        )
        return {
            "handoff": handoff.to_dict(),
            "offlineMessage": None if offline is None else offline.to_dict(),
        }

    async def list_handoffs(
        self, principal: AuthenticatedUser, workspace_id: str
    ) -> list[dict[str, Any]]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            handoffs = await HandoffsRepository(conn).list_for_workspace(workspace_id)
        return [handoff.to_dict() for handoff in handoffs]

    async def sync_handoff(self, event: OutboxEvent) -> str:
        handoff_id = event.payload.get("handoff_id")
        if not handoff_id:
            raise ValueError("handoff.sync payload missing handoff_id")
        async with tenant_context(self._pool, None) as conn:
            handoff = await HandoffsRepository(conn).find_by_id(str(handoff_id))
            if handoff is None:
                return "skipped"
            if handoff.status == "synced":
                return "skipped"
            settings = await HandoffSettingsRepository(conn).get(handoff.workspace_id)
        try:
            await self._sender.apply_handoff(
                tenant_id=handoff.tenant_id,
                conversation_id=handoff.conversation_id,
                summary=_summary_text(handoff),
                team_id=None if settings is None else settings.chatwoot_team_id,
                assignee_id=None if settings is None else settings.chatwoot_assignee_id,
            )
        except Exception as exc:  # ChatwootError and transport failures
            async with tenant_context(self._pool, handoff.tenant_id) as conn:
                await HandoffsRepository(conn).record_failure(
                    handoff.id, f"{type(exc).__name__}: {exc}"
                )
            self._logger.warn("HANDOFF_SYNC_FAILED", str(exc), handoff_id=handoff.id)
            raise
        async with tenant_context(self._pool, handoff.tenant_id) as conn:
            await HandoffsRepository(conn).mark_synced(handoff.id)
            await ConversationStatesRepository(conn).mark_awaiting_human(
                handoff.conversation_id
            )
        return "synced"

    # --- 反身同步 -------------------------------------------------------------

    async def apply_conversation_event(
        self,
        tenant_id: str,
        workspace_id: str,
        external_id: str,
        *,
        assignee_type: str | None,
        status: str | None,
    ) -> None:
        async with tenant_context(self._pool, tenant_id) as conn:
            state = await ConversationStatesRepository(conn).find_by_external(
                workspace_id, external_id
            )
            if state is None:
                return
            repo = ConversationStatesRepository(conn)
            if assignee_type == "user":
                await repo.mark_human_processing(state.id)
            if status in {"resolved", "closed"} and state.ai_status in {
                "human_processing",
                "awaiting_human",
                "pending_handoff",
            }:
                settings = await HandoffSettingsRepository(conn).get(workspace_id)
                strategy = "stay_silent" if settings is None else settings.recovery_strategy
                await repo.apply_recovery(state.id, strategy)

    # --- 离线留言 -------------------------------------------------------------

    async def list_offline(
        self, principal: AuthenticatedUser, workspace_id: str, status: str
    ) -> list[dict[str, Any]]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            messages = await OfflineMessagesRepository(conn).list_pending(
                workspace_id, status
            )
        return [message.to_dict() for message in messages]

    async def claim_offline(
        self, principal: AuthenticatedUser, workspace_id: str, message_id: str
    ) -> dict[str, Any]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            message = await OfflineMessagesRepository(conn).claim(
                message_id, principal.user_id
            )
        if message is None:
            raise AppError(409, "RESOURCE_CONFLICT", "offline message is not claimable")
        return message.to_dict()

    async def close_offline(
        self, principal: AuthenticatedUser, workspace_id: str, message_id: str
    ) -> None:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            closed = await OfflineMessagesRepository(conn).close(message_id)
        if not closed:
            raise AppError(404, "RESOURCE_NOT_FOUND", "offline message not found")

    async def _tenant_of(self, principal: AuthenticatedUser, workspace_id: str) -> str:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            workspace = await WorkspacesRepository(conn).find_by_id(workspace_id)
        if workspace is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "workspace not found")
        return workspace.tenant_id


def _validate_timezone(value: str) -> None:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise AppError(400, "PARAM_INVALID", "invalid timezone") from exc


def _validate_weekly_hours(value: dict[str, Any]) -> None:
    for day, intervals in value.items():
        if day not in {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}:
            raise AppError(400, "PARAM_INVALID", "invalid weekday")
        if not isinstance(intervals, list):
            raise AppError(400, "PARAM_INVALID", "weekly hours must be a list")
        for interval in intervals:
            if (
                not isinstance(interval, list)
                or len(interval) != 2
                or not all(isinstance(item, str) and ":" in item for item in interval)
            ):
                raise AppError(400, "PARAM_INVALID", "invalid time interval")


async def _last_customer_message(conn: Any, external_conversation_id: str) -> str | None:
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            """
            SELECT payload->>'content' AS content
              FROM support.support_events
             WHERE payload->>'conversation_id' = %s
               AND payload->>'message_type' = 'incoming'
               AND COALESCE(payload->>'content', '') <> ''
             ORDER BY COALESCE(provider_created_at, created_at) DESC
             LIMIT 1
            """,
            [external_conversation_id],
        )
        row = await cur.fetchone()
    return None if row is None or row["content"] is None else str(row["content"])


def _summary(last_message: str | None, reason: str) -> dict[str, Any]:
    return {
        "reason": reason,
        "lastMessage": None if last_message is None else last_message[:500],
    }


def _contact_info(contact: ContactRecord | None) -> dict[str, Any]:
    if contact is None:
        return {}
    return {
        "contactId": contact.id,
        "displayName": contact.display_name,
        "identifiers": contact.identifiers,
    }


def _summary_text(handoff: HandoffRecord) -> str:
    summary = handoff.summary
    lines = ["AI 转人工", f"原因：{handoff.reason}"]
    if summary.get("lastMessage"):
        lines.append(f"客户消息：{summary['lastMessage']}")
    if summary.get("draft"):
        lines.append(f"AI 建议（供参考）：{summary['draft']}")
    return "\n\n".join(lines)
