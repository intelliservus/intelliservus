from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from .pricing import PricingRates, unit_cost


@dataclass(frozen=True)
class UsageContext:
    tenant_id: str
    workspace_id: str
    agent_run_id: str | None = None
    agent_id: str | None = None
    agent_version_id: str | None = None
    conversation_id: str | None = None


class UsageRecorder:
    """用量记账：best-effort，失败只告警，不影响模型结果。"""

    def __init__(
        self,
        pool: AsyncConnectionPool,
        logger: JsonLogger,
        pricing: dict[str, PricingRates],
    ) -> None:
        self._pool = pool
        self._logger = logger
        self._pricing = pricing

    async def record(
        self,
        context: UsageContext,
        *,
        provider: str,
        model: str,
        usage_type: str,
        quantity: int,
        latency_ms: int | None = None,
    ) -> None:
        rate = unit_cost(self._pricing, model, usage_type)
        amount = round(quantity * rate, 6)
        try:
            async with tenant_context(self._pool, context.tenant_id) as conn:
                await conn.execute(
                    """
                    INSERT INTO analytics.usage_ledger
                      (tenant_id, workspace_id, agent_id, agent_version_id,
                       conversation_id, agent_run_id, provider, model,
                       usage_type, quantity, unit_cost, amount, latency_ms)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    [
                        context.tenant_id,
                        context.workspace_id,
                        context.agent_id,
                        context.agent_version_id,
                        context.conversation_id,
                        context.agent_run_id,
                        provider,
                        model,
                        usage_type,
                        quantity,
                        rate,
                        amount,
                        latency_ms,
                    ],
                )
        except Exception as error:  # noqa: BLE001 - 记账失败不阻断业务
            self._logger.warn(
                "USAGE_LEDGER_WRITE_FAILED",
                "usage ledger write failed",
                None,
                model=model,
                usage_type=usage_type,
                error=str(error),
            )


async def list_for_run(conn: Any, agent_run_id: str) -> list[dict[str, Any]]:
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            """
            SELECT id, provider, model, usage_type, quantity, latency_ms, occurred_at
              FROM analytics.usage_ledger
             WHERE agent_run_id = %s
             ORDER BY occurred_at
            """,
            [agent_run_id],
        )
        rows = await cur.fetchall()
    return [dict(row) for row in rows]


def _unused(_: Any) -> None:  # pragma: no cover - 保留类型占位
    return None
