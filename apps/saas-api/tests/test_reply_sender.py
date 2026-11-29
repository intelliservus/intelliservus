from __future__ import annotations

import io
from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.common.config import Settings
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.channel_mapping.reply import AI_DRAFT_LABEL, ReplySender
from saas_api.modules.support_adapter.repositories import ConversationsRepository
from support import create_tenant, execute, insert_returning

pytestmark = pytest.mark.usefixtures("clean_db")


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def send_message(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("send", kwargs))
        return {"id": 99}

    async def create_private_note(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("note", kwargs))
        return {"id": 7}

    async def add_labels(self, **kwargs: Any) -> None:
        self.calls.append(("add_labels", kwargs))

    async def remove_labels(self, **kwargs: Any) -> None:
        self.calls.append(("remove_labels", kwargs))

    async def issue_user_token(self, user_id: str) -> str:
        self.calls.append(("issue_token", {"user_id": user_id}))
        return "account-token"

    async def aclose(self) -> None:
        return None


async def _setup(admin_pool: AsyncConnectionPool) -> tuple[dict[str, Any], str]:
    tenant = await create_tenant(admin_pool, "Reply Tenant", suffixes=("a",))
    channel_id = str(
        await insert_returning(
            admin_pool,
            """
            INSERT INTO support.channels (tenant_id, workspace_id, inbox_id)
            VALUES (%s, %s, '1') RETURNING id
            """,
            [tenant["tenant_id"], tenant["workspace_ids"][0]],
        )
    )
    await execute(
        admin_pool,
        """
        INSERT INTO support.chatwoot_mappings
          (tenant_id, workspace_id, account_id, status, provisioning_step, provisioning_state)
        VALUES (%s, %s, '101', 'active', 'done', %s::jsonb)
        """,
        [
            tenant["tenant_id"],
            tenant["workspace_ids"][0],
            '{"user_id": "7"}',
        ],
    )
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        conversation_id = await ConversationsRepository(conn).ensure(
            tenant_id=tenant["tenant_id"],
            workspace_id=tenant["workspace_ids"][0],
            external_id="5",
            channel_id=channel_id,
        )
    return tenant, conversation_id


def _sender(
    client: FakeClient, settings: Settings, pool: AsyncConnectionPool
) -> ReplySender:
    return ReplySender(
        pool,
        settings,
        JsonLogger("test", io.StringIO()),
        client_factory=lambda: client,  # type: ignore[arg-type,return-value]
    )


async def test_reply_sender_uses_account_token_and_sends(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id = await _setup(admin_pool)
    client = FakeClient()
    sender = _sender(client, settings, admin_pool)

    result = await sender.send(
        tenant_id=tenant["tenant_id"], conversation_id=conversation_id, content="您好"
    )

    assert result.ok
    assert result.external_id == "99"
    assert ("issue_token", {"user_id": "7"}) in client.calls
    assert client.calls[-1][0] == "send"


async def test_reply_sender_syncs_note_and_clears_label(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id = await _setup(admin_pool)
    client = FakeClient()
    sender = _sender(client, settings, admin_pool)

    note = await sender.sync_draft_note(
        tenant_id=tenant["tenant_id"], conversation_id=conversation_id, content="草稿"
    )
    await sender.clear_draft_label(
        tenant_id=tenant["tenant_id"], conversation_id=conversation_id
    )

    assert note == "7"
    adds = [call for call in client.calls if call[0] == "add_labels"]
    removes = [call for call in client.calls if call[0] == "remove_labels"]
    assert adds[0][1]["labels"] == [AI_DRAFT_LABEL]
    assert removes[0][1]["labels"] == [AI_DRAFT_LABEL]
