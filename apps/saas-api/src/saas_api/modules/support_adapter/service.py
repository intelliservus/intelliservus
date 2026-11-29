from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any, Literal

from psycopg.errors import ForeignKeyViolation
from psycopg_pool import AsyncConnectionPool

from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..agent_runtime.drafts import mark_adopted
from .adapter import MESSAGE_EVENTS, should_filter, to_standard_event
from .mapping import MappingResolver, Unresolved
from .repositories import (
    ContactsRepository,
    ConversationsRepository,
    ConversationStatesRepository,
    MessageProcessingRepository,
    MessagesRepository,
    OutboxEvent,
    OutboxRepository,
    SupportEventsRepository,
)

ProcessingOutcome = Literal["filtered", "pending_mapping", "published", "skipped_duplicate"]

CONTACT_EVENTS = frozenset({"contact_created", "contact_updated"})
CONVERSATION_EVENTS = frozenset(
    {
        "conversation_created",
        "conversation_updated",
        "conversation_status_changed",
    }
)
AI_BLOCKED_STATUSES = frozenset(
    {"pending_handoff", "awaiting_human", "human_processing", "human_closed",
     "resolved", "closed"}
)

PROCESSING_TYPE_AGENT_RUN = "agent_run"
AGENT_RUN_REQUESTED = "agent.run.requested"


class ProcessingError(Exception):
    """消费失败。`permanent` 决定进重试还是直接死信（事实源 §5.7）。"""

    def __init__(self, message: str, *, permanent: bool) -> None:
        super().__init__(message)
        self.permanent = permanent


class SupportAdapterService:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        resolver: MappingResolver,
        logger: JsonLogger,
    ) -> None:
        self._pool = pool
        self._resolver = resolver
        self._logger = logger

    async def _apply_conversation_event(self, mapping: Any, record: Any) -> None:
        from ..handoff.repositories import HandoffSettingsRepository

        payload = record.payload
        external_id = payload.get("conversation_id")
        if external_id is None:
            external_id = payload.get("id")
        if external_id is None:
            return
        async with tenant_context(self._pool, mapping.tenant_id) as conn:
            repo = ConversationStatesRepository(conn)
            state = await repo.find_by_external(
                mapping.workspace_id, str(external_id)
            )
            if state is None:
                return
            if payload.get("assignee_type") == "user":
                await repo.mark_human_processing(state.id)
            if payload.get("status") in {"resolved", "closed"} and state.ai_status in {
                "human_processing",
                "awaiting_human",
                "pending_handoff",
            }:
                settings = await HandoffSettingsRepository(conn).get(
                    mapping.workspace_id
                )
                strategy = (
                    "stay_silent" if settings is None else settings.recovery_strategy
                )
                await repo.apply_recovery(state.id, strategy)

    async def process(self, event: OutboxEvent) -> ProcessingOutcome:
        support_event_id = event.payload.get("support_event_id")
        if not support_event_id:
            raise ProcessingError("missing support_event_id", permanent=True)

        async with tenant_context(self._pool, None) as conn:
            record = await SupportEventsRepository(conn).find(str(support_event_id))
        if record is None:
            raise ProcessingError("support event not found", permanent=True)

        normalized = to_standard_event(record.payload, record.provider_created_at)
        decision = should_filter(normalized)
        if decision.dropped:
            async with tenant_context(self._pool, None) as conn:
                await SupportEventsRepository(conn).mark_status(record.id, "filtered")
            self._logger.info(
                "MESSAGE_FILTERED",
                "event dropped by filter chain",
                None,
                support_event_id=record.id,
                reason=decision.reason,
            )
            return "filtered"

        async with tenant_context(self._pool, None) as conn:
            mapping = await self._resolver.resolve(
                conn,
                provider="chatwoot",
                account_id=normalized.account_id,
                inbox_id=normalized.inbox_id,
            )
        if isinstance(mapping, Unresolved):
            async with tenant_context(self._pool, None) as conn:
                await SupportEventsRepository(conn).mark_status(record.id, "pending_mapping")
            self._logger.info(
                "SUPPORT_EVENT_PENDING_MAPPING",
                "event parked until channel mapping exists",
                None,
                support_event_id=record.id,
                reason=mapping.reason,
            )
            return "pending_mapping"

        external_message_id = normalized.external_message_id
        external_conversation_id = normalized.external_conversation_id
        if (
            normalized.raw_event_type in CONTACT_EVENTS
            and mapping.channel_id is not None
            and external_message_id is not None
        ):
            identifier = record.payload.get("contact_identifier")
            async with tenant_context(self._pool, mapping.tenant_id) as conn:
                try:
                    async with conn.transaction():
                        await ContactsRepository(conn).ensure(
                            tenant_id=mapping.tenant_id,
                            workspace_id=mapping.workspace_id,
                            channel_id=mapping.channel_id,
                            external_contact_id=external_message_id,
                            display_name=record.payload.get("contact_name"),
                            identifiers=(
                                {} if identifier is None else {"identifier": str(identifier)}
                            ),
                        )
                except ForeignKeyViolation:
                    self._logger.warn(
                        "CONTACT_CHANNEL_INVALID",
                        "channel does not exist for contact event",
                        support_event_id=record.id,
                    )
        if normalized.raw_event_type in CONVERSATION_EVENTS:
            await self._apply_conversation_event(mapping, record)
            async with tenant_context(self._pool, mapping.tenant_id) as conn:
                await SupportEventsRepository(conn).mark_status(
                    record.id,
                    "published",
                    tenant_id=mapping.tenant_id,
                    workspace_id=mapping.workspace_id,
                )
            return "published"
        if (
            normalized.raw_event_type not in MESSAGE_EVENTS
            or external_message_id is None
            or external_conversation_id is None
        ):
            async with tenant_context(self._pool, mapping.tenant_id) as conn:
                await SupportEventsRepository(conn).mark_status(
                    record.id,
                    "published",
                    tenant_id=mapping.tenant_id,
                    workspace_id=mapping.workspace_id,
                )
            return "published"

        async with tenant_context(self._pool, mapping.tenant_id) as conn:
            conversation_id = await ConversationsRepository(conn).ensure(
                tenant_id=mapping.tenant_id,
                workspace_id=mapping.workspace_id,
                external_id=external_conversation_id,
                channel_id=mapping.channel_id,
                provider_created_at=normalized.provider_created_at,
            )
            if normalized.message_type == "outgoing":
                messages = MessagesRepository(conn)
                await messages.ensure(
                    tenant_id=mapping.tenant_id,
                    workspace_id=mapping.workspace_id,
                    conversation_id=conversation_id,
                    external_id=external_message_id,
                    direction="outbound",
                    provider_created_at=normalized.provider_created_at,
                    content_ref=_content_ref(normalized.content),
                    sender_type=normalized.sender_type,
                    is_ai=False,
                )
                is_ai = await messages.is_ai_message(
                    conversation_id, external_message_id
                )
                if not is_ai and normalized.sender_type in {"user", "agent"}:
                    await mark_adopted(conn, conversation_id)
                await SupportEventsRepository(conn).mark_status(
                    record.id,
                    "published",
                    tenant_id=mapping.tenant_id,
                    workspace_id=mapping.workspace_id,
                )
                return "published"
            if normalized.sender_id and mapping.channel_id is not None:
                try:
                    async with conn.transaction():
                        contact_id = await ContactsRepository(conn).ensure(
                            tenant_id=mapping.tenant_id,
                            workspace_id=mapping.workspace_id,
                            channel_id=mapping.channel_id,
                            external_contact_id=normalized.sender_id,
                            identifiers={"sender_id": normalized.sender_id},
                        )
                        await ConversationsRepository(conn).set_contact(
                            conversation_id, contact_id
                        )
                except ForeignKeyViolation:
                    self._logger.warn(
                        "CONTACT_CHANNEL_INVALID",
                        "channel does not exist for inbound message",
                        support_event_id=record.id,
                    )
            message_id = await MessagesRepository(conn).ensure(
                tenant_id=mapping.tenant_id,
                workspace_id=mapping.workspace_id,
                conversation_id=conversation_id,
                external_id=external_message_id,
                direction="inbound",
                provider_created_at=normalized.provider_created_at,
                content_ref=_content_ref(normalized.content),
                sender_type="contact",
            )
            state = await ConversationStatesRepository(conn).find_state(conversation_id)
            if state is not None and state.ai_status in AI_BLOCKED_STATUSES:
                await SupportEventsRepository(conn).mark_status(
                    record.id,
                    "published",
                    tenant_id=mapping.tenant_id,
                    workspace_id=mapping.workspace_id,
                )
                return "published"
            record_id = await MessageProcessingRepository(conn).claim(
                tenant_id=mapping.tenant_id,
                workspace_id=mapping.workspace_id,
                message_id=message_id,
                processing_type=PROCESSING_TYPE_AGENT_RUN,
            )
            await SupportEventsRepository(conn).mark_status(
                record.id,
                "published",
                tenant_id=mapping.tenant_id,
                workspace_id=mapping.workspace_id,
            )
            if record_id is not None and mapping.default_agent_id is not None:
                await OutboxRepository(conn).enqueue(
                    event_type=AGENT_RUN_REQUESTED,
                    tenant_id=mapping.tenant_id,
                    workspace_id=mapping.workspace_id,
                    payload={
                        "support_event_id": record.id,
                        "message_id": message_id,
                        "conversation_id": conversation_id,
                        "channel_id": mapping.channel_id,
                        "agent_id": mapping.default_agent_id,
                    },
                    occurred_at=datetime.now(UTC),
                    trace_id=record.trace_id,
                )

        if record_id is None:
            self._logger.info(
                "MESSAGE_SKIPPED_DUPLICATE",
                "message already claimed by another processing record",
                None,
                support_event_id=record.id,
            )
            return "skipped_duplicate"

        self._logger.info(
            "MESSAGE_PUBLISHED",
            "message persisted for downstream coordination",
            None,
            support_event_id=record.id,
            processing_record_id=record_id,
        )
        return "published"


def _content_ref(content: Any) -> str | None:
    if content is None:
        return None
    return "sha256:" + hashlib.sha256(str(content).encode("utf-8")).hexdigest()[:32]
