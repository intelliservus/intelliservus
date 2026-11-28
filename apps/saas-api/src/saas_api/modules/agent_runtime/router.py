from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from ...common.dependencies import logger_of, pool_of, settings_of
from ...common.envelope import envelope
from ..auth.guards import require_permission
from ..auth.principal import AuthenticatedUser
from .service import AgentRunService

router = APIRouter()


@router.get("/agent-runs/{run_id}")
async def get_agent_run(
    run_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("run:read"))],
) -> dict[str, Any]:
    service = AgentRunService(
        pool_of(request), settings_of(request), logger_of(request)
    )
    return envelope(await service.get_run(principal, str(run_id)))
