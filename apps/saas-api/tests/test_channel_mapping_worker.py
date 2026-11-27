from __future__ import annotations

import io
import json
from datetime import UTC, datetime
from uuid import uuid4

from psycopg_pool import AsyncConnectionPool

from saas_api.common.logging import JsonLogger
from saas_api.modules.channel_mapping.handlers import BackfillHandler
from saas_api.modules.support_adapter.repositories import OutboxEvent, OutboxRepository
from saas_api.worker import Worker
from support import create_tenant, fetch_all, fetch_one, insert_returning


class UnusedService:
    async def process(self, event: OutboxEvent) -> str:
        raise AssertionError("support events should not be routed here")


async def seed_pending_event(
    admin_pool: AsyncConnectionPool, *, account_id: str
) -> str:
    delivery_id = await insert_returning(
        admin_pool,
        """
        INSERT INTO integration.webhook_deliveries (provider, account_id, delivery_key)
        VALUES ('chatwoot', %s, %s) RETURNING id
        """,
        [account_id, f"delivery-{uuid4()}"],
    )
    event_id = await insert_returning(
        admin_pool,
        """
        INSERT INTO support.support_events (delivery_id, event_type, payload, status, trace_id)
        VALUES (%s, 'message_created', %s::jsonb, 'pending_mapping', 'trace-original')
        RETURNING id
        """,
        [delivery_id, json.dumps({"account_id": account_id, "id": 1})],
    )
    return str(event_id)


def backfill_event(account_id: str) -> OutboxEvent:
    return OutboxEvent(
        id=str(uuid4()),
        event_type="mapping.backfill",
        schema_version=1,
        tenant_id=None,
        workspace_id=None,
        trace_id="trace-backfill",
        attempt=1,
        retry_of=None,
        payload={"account_id": account_id},
    )


async def test_backfill_requeues_only_matching_events_and_is_idempotent(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    await create_tenant(admin_pool, "Backfill Tenant", suffixes=("a",))
    target = await seed_pending_event(admin_pool, account_id="200")
    await seed_pending_event(admin_pool, account_id="999")
    handler = BackfillHandler(app_pool, JsonLogger("test", io.StringIO()))

    first = await handler.handle(backfill_event("200"))
    second = await handler.handle(backfill_event("200"))

    assert first == "backfilled:1"
    assert second == "backfilled:0"
    rows = await fetch_all(
        admin_pool,
        "SELECT payload, trace_id FROM integration.outbox_events "
        "WHERE event_type = 'support.event.received'",
    )
    assert rows == [
        {"payload": {"support_event_id": target}, "trace_id": "trace-original"}
    ]


async def test_worker_dispatches_backfill_and_marks_completed(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    log_stream: io.StringIO,
    password_hash: str,
    clean_db: None,
) -> None:
    await create_tenant(admin_pool, "Dispatch Tenant", suffixes=("a",))
    await seed_pending_event(admin_pool, account_id="200")
    async with app_pool.connection() as conn:
        async with conn.transaction():
            await OutboxRepository(conn).enqueue(
                event_type="mapping.backfill",
                payload={"account_id": "200"},
                occurred_at=datetime.now(UTC),
                trace_id="trace-backfill",
            )
    worker = Worker(
        app_pool,
        UnusedService(),  # type: ignore[arg-type]
        JsonLogger("test", log_stream),
        worker_id="worker-backfill",
        handlers={
            "mapping.backfill": BackfillHandler(
                app_pool, JsonLogger("test", log_stream)
            )
        },
    )

    assert await worker.process_once() is True

    backfill = await fetch_one(
        admin_pool,
        "SELECT status FROM integration.outbox_events WHERE event_type = 'mapping.backfill'",
    )
    assert backfill == {"status": "completed"}
    requeued = await fetch_all(
        admin_pool,
        "SELECT status FROM integration.outbox_events WHERE event_type = 'support.event.received'",
    )
    assert requeued == [{"status": "pending"}]


async def test_unknown_event_type_goes_to_dead_letter(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    log_stream: io.StringIO,
    clean_db: None,
) -> None:
    async with app_pool.connection() as conn:
        async with conn.transaction():
            await OutboxRepository(conn).enqueue(
                event_type="mystery.event",
                payload={},
                occurred_at=datetime.now(UTC),
                trace_id="trace-mystery",
            )
    worker = Worker(
        app_pool,
        UnusedService(),  # type: ignore[arg-type]
        JsonLogger("test", log_stream),
        worker_id="worker-mystery",
    )

    assert await worker.process_once() is True

    row = await fetch_one(
        admin_pool, "SELECT status, last_error FROM integration.outbox_events"
    )
    assert row is not None
    assert row["status"] == "dead_letter"
    assert "unknown event type" in row["last_error"]
