from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from ...common.dependencies import logger_of, pool_of
from ...common.envelope import envelope
from ..auth.guards import require_permission
from ..auth.principal import AuthenticatedUser
from .log_service import AuditLogService

router = APIRouter()


@router.get("/audit-logs")
async def list_audit_logs(
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("audit:read"))],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
    action: str | None = None,
    decision: str | None = None,
    resource_type: Annotated[str | None, Query(alias="resourceType")] = None,
    actor_id: Annotated[str | None, Query(alias="actorId")] = None,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, Any]:
    service = AuditLogService(pool_of(request), logger_of(request))
    return envelope(
        await service.list_logs(
            principal,
            limit=limit,
            cursor=cursor,
            action=action,
            decision=decision,
            resource_type=resource_type,
            actor_id=actor_id,
            start=start,
            end=end,
        )
    )
