from __future__ import annotations

import io
from typing import Any

from psycopg_pool import AsyncConnectionPool

from saas_api.common.logging import JsonLogger
from saas_api.modules.support_adapter.mapping import ChannelMapping, Unresolved
from saas_api.modules.support_adapter.service import SupportAdapterService
from support import create_tenant, fetch_all, fetch_one, insert_returning, seed_support_event

MESSAGE: dict[str, Any] = {
    "event": "message_created",
    "id": 12,
    "content": "我想查询订单",
    "message_type": "incoming",
    "private": False,
    "created_at": "2026-11-25T12:30:39.019Z",
    "account": {"id": 1},
    "inbox": {"id": 1},
    "conversation": {"id": 5},
    "sender": {"id": 9, "type": "contact"},
}

CONTACT: dict[str, Any] = {
    "event": "contact_created",
    "id": 77,
    "name": "Alice",
    "identifier": "cust-1",
    "account": {"id": 1},
    "inbox": {"id": 1},
}


class StubResolver:
    def __init__(self, result: ChannelMapping | Unresolved) -> None:
        self._result = result

    async def resolve(
        self,
        conn: Any,
        *,
        provider: str,
        account_id: str,
        inbox_id: str | None,
    ) -> ChannelMapping | Unresolved:
        return self._result


async def _setup(
    admin_pool: AsyncConnectionPool, name: str = "Identity Tenant"
) -> tuple[dict[str, Any], str, ChannelMapping]:
    tenant = await create_tenant(admin_pool, name, suffixes=("a",))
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
    mapping = ChannelMapping(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        channel_id=channel_id,
    )
    return tenant, channel_id, mapping


def _service(pool: AsyncConnectionPool, mapping: ChannelMapping) -> SupportAdapterService:
    return SupportAdapterService(pool, StubResolver(mapping), JsonLogger("test", io.StringIO()))


async def test_inbound_message_creates_contact_and_links_conversation(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool, clean_db: None
) -> None:
    _, channel_id, mapping = await _setup(admin_pool)
    event = await seed_support_event(app_pool, MESSAGE)

    outcome = await _service(app_pool, mapping).process(event)

    assert outcome == "published"
    contact = await fetch_one(
        admin_pool,
        "SELECT external_contact_id, channel_id, identifiers FROM support.support_contacts",
    )
    assert contact is not None
    assert contact["external_contact_id"] == "9"
    assert str(contact["channel_id"]) == channel_id
    assert contact["identifiers"] == {"sender_id": "9"}
    conversation = await fetch_one(
        admin_pool, "SELECT contact_id FROM support.conversations"
    )
    assert conversation is not None and conversation["contact_id"] is not None


async def test_same_sender_reuses_contact(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool, clean_db: None
) -> None:
    _, _, mapping = await _setup(admin_pool)
    first = await seed_support_event(app_pool, MESSAGE)
    second = await seed_support_event(app_pool, {**MESSAGE, "id": 13})
    service = _service(app_pool, mapping)

    assert await service.process(first) == "published"
    assert await service.process(second) == "published"

    contacts = await fetch_all(admin_pool, "SELECT id FROM support.support_contacts")
    assert len(contacts) == 1


async def test_contact_event_updates_profile_without_conversation(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool, clean_db: None
) -> None:
    _, _, mapping = await _setup(admin_pool)
    event = await seed_support_event(app_pool, CONTACT)

    outcome = await _service(app_pool, mapping).process(event)

    assert outcome == "published"
    contact = await fetch_one(
        admin_pool,
        "SELECT external_contact_id, display_name, identifiers FROM support.support_contacts",
    )
    assert contact is not None
    assert contact["external_contact_id"] == "77"
    assert contact["display_name"] == "Alice"
    assert contact["identifiers"] == {"identifier": "cust-1"}
    assert await fetch_all(admin_pool, "SELECT 1 FROM support.messages") == []


async def test_missing_sender_does_not_create_contact(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool, clean_db: None
) -> None:
    _, _, mapping = await _setup(admin_pool)
    payload = {**MESSAGE}
    payload.pop("sender")
    event = await seed_support_event(app_pool, payload)

    outcome = await _service(app_pool, mapping).process(event)

    assert outcome == "published"
    assert await fetch_all(admin_pool, "SELECT 1 FROM support.support_contacts") == []
    assert len(await fetch_all(admin_pool, "SELECT 1 FROM support.messages")) == 1


async def test_same_external_id_in_two_tenants_stays_separate(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool, clean_db: None
) -> None:
    _, _, alpha_mapping = await _setup(admin_pool, "Alpha")
    _, _, beta_mapping = await _setup(admin_pool, "Beta")
    first = await seed_support_event(app_pool, MESSAGE)
    second = await seed_support_event(app_pool, MESSAGE)

    await _service(app_pool, alpha_mapping).process(first)
    await _service(app_pool, beta_mapping).process(second)

    rows = await fetch_all(
        admin_pool,
        "SELECT tenant_id FROM support.support_contacts ORDER BY tenant_id",
    )
    assert len(rows) == 2
    assert {str(row["tenant_id"]) for row in rows} == {
        alpha_mapping.tenant_id,
        beta_mapping.tenant_id,
    }


async def test_same_external_id_across_channels_creates_two_contacts(
    app_pool: AsyncConnectionPool, admin_pool: AsyncConnectionPool, clean_db: None
) -> None:
    tenant, _, first_mapping = await _setup(admin_pool, "Channels")
    second_channel = str(
        await insert_returning(
            admin_pool,
            """
            INSERT INTO support.channels (tenant_id, workspace_id, inbox_id)
            VALUES (%s, %s, '2') RETURNING id
            """,
            [tenant["tenant_id"], tenant["workspace_ids"][0]],
        )
    )
    second_mapping = ChannelMapping(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        channel_id=second_channel,
    )
    await _service(app_pool, first_mapping).process(
        await seed_support_event(app_pool, MESSAGE)
    )
    await _service(app_pool, second_mapping).process(
        await seed_support_event(app_pool, MESSAGE)
    )

    contacts = await fetch_all(
        admin_pool,
        "SELECT channel_id FROM support.support_contacts ORDER BY channel_id",
    )
    assert len(contacts) == 2
    assert {str(row["channel_id"]) for row in contacts} == {
        first_mapping.channel_id,
        second_channel,
    }
