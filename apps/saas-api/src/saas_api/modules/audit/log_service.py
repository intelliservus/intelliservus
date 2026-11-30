from __future__ import annotations

import base64
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from psycopg_pool import AsyncConnectionPool

from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..auth.principal import AuthenticatedUser
from .repositories import AuditLogRecord, AuditLogsRepository

MAX_LIMIT = 200


class AuditLogService:
    def __init__(self, pool: AsyncConnectionPool, logger: JsonLogger) -> None:
        self._pool = pool
        self._logger = logger

    async def list_logs(
        self,
        principal: AuthenticatedUser,
        *,
        limit: int,
        cursor: str | None,
        action: str | None,
        decision: str | None,
        resource_type: str | None,
        actor_id: str | None,
        start: str | None,
        end: str | None,
    ) -> dict[str, Any]:
        if limit < 1 or limit > MAX_LIMIT:
            raise AppError(400, "PARAM_INVALID", "limit must be between 1 and 200")
        if decision is not None and decision not in {"allow", "deny"}:
            raise AppError(400, "PARAM_INVALID", "decision must be allow or deny")
        actor_uuid = None
        if actor_id is not None:
            try:
                actor_uuid = str(uuid.UUID(actor_id))
            except ValueError as exc:
                raise AppError(400, "PARAM_INVALID", "actorId must be a UUID") from exc

        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")

        async with tenant_context(self._pool, scope) as conn:
            rows = await AuditLogsRepository(conn).list_page(
                limit=limit,
                cursor=_decode_cursor(cursor) if cursor else None,
                action=action,
                decision=decision,
                resource_type=resource_type,
                actor_id=actor_uuid,
                start=_parse_time(start, "start"),
                end=_parse_time(end, "end"),
            )

        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            next_cursor = _encode_cursor(items[-1])
        return {
            "items": [item.to_dict() for item in items],
            "next_cursor": next_cursor,
        }


def _encode_cursor(record: AuditLogRecord) -> str:
    raw = json.dumps({"t": record.created_at.isoformat(), "id": record.id})
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def _decode_cursor(raw: str) -> tuple[datetime, int]:
    try:
        padded = raw + "=" * (-len(raw) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        created_at = datetime.fromisoformat(str(payload["t"]))
        log_id = int(payload["id"])
    except Exception as exc:  # noqa: BLE001 - 统一转成参数错误
        raise AppError(400, "PARAM_INVALID", "invalid cursor") from exc
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    return created_at, log_id


def _parse_time(raw: str | None, name: str) -> datetime | None:
    if raw is None:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise AppError(400, "PARAM_INVALID", f"{name} must be an ISO8601 time") from exc
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
