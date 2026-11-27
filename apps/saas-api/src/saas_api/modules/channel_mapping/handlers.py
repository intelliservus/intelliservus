from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..support_adapter.repositories import OutboxEvent
from ..support_adapter.service import ProcessingError
from .provisioning import ProvisioningService


class ProvisioningHandler:
    def __init__(self, provisioning: ProvisioningService) -> None:
        self._provisioning = provisioning

    async def handle(self, event: OutboxEvent) -> str:
        mapping_id = event.payload.get("mapping_id")
        if not mapping_id:
            raise ProcessingError("missing mapping_id", permanent=True)
        mapping = await self._provisioning.provision(
            str(mapping_id), trace_id=event.trace_id
        )
        return mapping.status


class BackfillHandler:
    """映射生效后把该 account 的待映射事件重新入队；`NOT EXISTS` 保证幂等。"""

    def __init__(self, pool: AsyncConnectionPool, logger: JsonLogger) -> None:
        self._pool = pool
        self._logger = logger

    async def handle(self, event: OutboxEvent) -> str:
        account_id = event.payload.get("account_id")
        if not account_id:
            raise ProcessingError("missing account_id", permanent=True)

        async with tenant_context(self._pool, None) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO integration.outbox_events
                      (event_type, trace_id, occurred_at, payload)
                    SELECT 'support.event.received', s.trace_id, now(),
                           jsonb_build_object('support_event_id', s.id)
                      FROM support.support_events s
                     WHERE s.status = 'pending_mapping'
                       AND s.payload->>'account_id' = %s
                       AND NOT EXISTS (
                         SELECT 1 FROM integration.outbox_events o
                          WHERE o.payload->>'support_event_id' = s.id::text
                       )
                    """,
                    [str(account_id)],
                )
                count = cur.rowcount

        self._logger.info(
            "CHANNEL_BACKFILLED",
            "pending events requeued after mapping",
            None,
            account_id=str(account_id),
            count=count,
        )
        return f"backfilled:{count}"
