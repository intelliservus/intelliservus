from __future__ import annotations

import io
from typing import Any
from uuid import uuid4

import pytest
from psycopg_pool import AsyncConnectionPool
from test_runtime_service import seed_agent, seed_conversation

from saas_api.common.config import Settings
from saas_api.common.errors import AppError
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.agent_runtime.delivery import DraftService
from saas_api.modules.agent_runtime.drafts import ReplyDraftsRepository
from saas_api.modules.agent_runtime.repositories import AgentRunsRepository
from saas_api.modules.auth.principal import AuthenticatedUser
from saas_api.modules.channel_mapping.reply import SendResult
from support import create_tenant, execute, fetch_one

pytestmark = pytest.mark.usefixtures("clean_db")


class FakeSender:
    def __init__(self, result: SendResult | None = None) -> None:
        self.result = result or SendResult(ok=True, external_id="msg-1")
        self.sent: list[str] = []
        self.notes: list[str] = []
        self.labels_cleared = 0

    async def send(self, *, tenant_id: str, conversation_id: str, content: str) -> SendResult:
        self.sent.append(content)
        return self.result

    async def sync_draft_note(
        self, *, tenant_id: str, conversation_id: str, content: str
    ) -> str | None:
        self.notes.append(content)
        return "note-1"

    async def clear_draft_label(self, *, tenant_id: str, conversation_id: str) -> None:
        self.labels_cleared += 1


async def _setup(
    admin_pool: AsyncConnectionPool,
) -> tuple[dict[str, Any], str, str, str]:
    tenant = await create_tenant(admin_pool, "Autonomy Tenant", suffixes=("a",))
    agent = await seed_agent(admin_pool, tenant)
    conversation_id = await seed_conversation(admin_pool, tenant)
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        run_id = await AgentRunsRepository(conn).create_if_absent(
            tenant_id=tenant["tenant_id"],
            workspace_id=tenant["workspace_ids"][0],
            conversation_id=conversation_id,
            channel_id=None,
            input_message_id=str(uuid4()),
            agent_id=agent["agent_id"],
            agent_version_id=agent["version_id"],
            trace_id="trace-1",
        )
        assert run_id is not None
        await conn.execute(
            "UPDATE agent.agent_runs SET state = 'succeeded', output_draft = %s WHERE id = %s",
            ["建议回复", run_id],
        )
    return tenant, conversation_id, run_id, agent["version_id"]


def _service(
    admin_pool: AsyncConnectionPool, settings: Settings, sender: FakeSender
) -> DraftService:
    return DraftService(
        admin_pool, settings, JsonLogger("test", io.StringIO()), reply_sender=sender  # type: ignore[arg-type]
    )


def _principal(tenant_id: str) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id="11111111-1111-1111-1111-111111111111",
        scope="tenant",
        tenant_id=tenant_id,
        permissions=["run:read", "run:confirm"],
        jti="test",
    )


async def test_a1_creates_pending_draft_with_note(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, run_id, _ = await _setup(admin_pool)
    sender = FakeSender()

    draft = await _service(admin_pool, settings, sender).handle_run_success(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        run_id=run_id,
        content="建议回复",
        autonomy="A1",
    )

    assert draft.state == "pending"
    assert sender.notes and sender.sent == []
    assert draft.note_external_id == "note-1"


async def test_confirm_sends_once_and_sets_ai_replied(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, run_id, _ = await _setup(admin_pool)
    sender = FakeSender()
    service = _service(admin_pool, settings, sender)
    draft = await service.handle_run_success(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        run_id=run_id,
        content="建议回复",
        autonomy="A1",
    )
    principal = _principal(tenant["tenant_id"])

    sent = await service.confirm(principal, draft.id)
    with pytest.raises(AppError) as error:
        await service.confirm(principal, draft.id)

    assert sent.state == "sent"
    assert sender.sent == ["建议回复"]
    assert error.value.status == 409
    conversation = await fetch_one(
        admin_pool,
        "SELECT ai_status, state_version FROM support.conversations",
    )
    assert conversation == {"ai_status": "ai_replied", "state_version": 1}
    message = await fetch_one(
        admin_pool, "SELECT is_ai, direction FROM support.messages"
    )
    assert message == {"is_ai": True, "direction": "outbound"}


async def test_modified_confirmation_sends_new_content(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, run_id, _ = await _setup(admin_pool)
    sender = FakeSender()
    service = _service(admin_pool, settings, sender)
    draft = await service.handle_run_success(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        run_id=run_id,
        content="原文",
        autonomy="A1",
    )

    await service.confirm(_principal(tenant["tenant_id"]), draft.id, content="修改后")

    assert sender.sent == ["修改后"]


async def test_send_gate_blocks_human_processing_and_limit(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, run_id, _ = await _setup(admin_pool)
    sender = FakeSender()
    service = _service(admin_pool, settings, sender)
    draft = await service.handle_run_success(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        run_id=run_id,
        content="建议回复",
        autonomy="A1",
    )
    await execute(
        admin_pool, "UPDATE support.conversations SET ai_status = 'human_processing'"
    )

    with pytest.raises(AppError) as error:
        await service.confirm(_principal(tenant["tenant_id"]), draft.id)
    assert error.value.status == 409
    assert sender.sent == []


async def test_reply_limit_blocks_send(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, run_id, _ = await _setup(admin_pool)
    sender = FakeSender()
    service = _service(admin_pool, settings, sender)
    draft = await service.handle_run_success(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        run_id=run_id,
        content="建议回复",
        autonomy="A1",
    )
    for index in range(settings.ai_reply_limit):
        await execute(
            admin_pool,
            """
            INSERT INTO support.messages
              (tenant_id, workspace_id, conversation_id, external_id, direction,
               provider_created_at, is_ai)
            VALUES (%s, %s, %s, %s, 'outbound', now(), true)
            """,
            [
                tenant["tenant_id"],
                tenant["workspace_ids"][0],
                conversation_id,
                f"ai-{index}",
            ],
        )

    with pytest.raises(AppError):
        await service.confirm(_principal(tenant["tenant_id"]), draft.id)
    assert sender.sent == []


async def test_a2_auto_sends(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, run_id, _ = await _setup(admin_pool)
    sender = FakeSender()

    await _service(admin_pool, settings, sender).handle_run_success(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        run_id=run_id,
        content="自动回复",
        autonomy="A2",
    )

    row = await fetch_one(admin_pool, "SELECT state FROM agent.reply_drafts")
    assert row == {"state": "sent"}
    assert sender.sent == ["自动回复"]
    assert sender.notes == []


async def test_reject_and_adoption(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, run_id, _ = await _setup(admin_pool)
    sender = FakeSender()
    service = _service(admin_pool, settings, sender)
    draft = await service.handle_run_success(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        run_id=run_id,
        content="建议回复",
        autonomy="A1",
    )

    rejected = await service.reject(
        _principal(tenant["tenant_id"]), draft.id, "不合适"
    )

    assert rejected.state == "rejected"
    assert sender.labels_cleared == 1
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        updated = await ReplyDraftsRepository(conn).mark_adopted(conversation_id)
    assert updated == 0


async def test_mark_adopted_only_affects_pending(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, run_id, _ = await _setup(admin_pool)
    sender = FakeSender()
    service = _service(admin_pool, settings, sender)
    draft = await service.handle_run_success(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        run_id=run_id,
        content="建议回复",
        autonomy="A1",
    )
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        updated = await ReplyDraftsRepository(conn).mark_adopted(conversation_id)
        record = await ReplyDraftsRepository(conn).find_by_id(draft.id)

    assert updated == 1
    assert record is not None and record.state == "adopted_manually"
    with pytest.raises(AppError):
        await service.confirm(_principal(tenant["tenant_id"]), draft.id)
