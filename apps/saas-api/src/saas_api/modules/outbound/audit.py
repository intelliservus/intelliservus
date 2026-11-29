from __future__ import annotations

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from .addresses import mask_url
from .gateway import OutboundRequest


class OutboundAuditWriter:
    def __init__(self, pool: AsyncConnectionPool | None, logger: JsonLogger) -> None:
        self._pool = pool
        self._logger = logger

    async def record(
        self,
        request: OutboundRequest,
        *,
        decision: str,
        url: str,
        host: str,
        ips: tuple[str, ...],
        chain: list[str],
        status: int | None,
        latency_ms: int,
        reason: str | None = None,
    ) -> None:
        if self._pool is None:
            return
        try:
            async with tenant_context(self._pool, request.tenant_id) as conn:
                await conn.execute(
                    """
                    INSERT INTO audit.outbound_request_audits
                      (tenant_id, workspace_id, agent_run_id, execution_id, module,
                       profile, target_host, url_masked, resolved_ips,
                       redirect_chain, decision, status, latency_ms, block_reason)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    [
                        request.tenant_id,
                        request.workspace_id,
                        request.agent_run_id,
                        request.execution_id,
                        request.module,
                        request.profile,
                        host or None,
                        mask_url(url),
                        list(ips),
                        Jsonb(chain),
                        decision,
                        None if status is None else str(status),
                        latency_ms,
                        reason,
                    ],
                )
        except Exception as exc:  # 审计写失败不能吞掉原始判定
            self._logger.warn("OUTBOUND_AUDIT_FAILED", str(exc), decision=decision)
