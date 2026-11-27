from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from ...common.dependencies import logger_of, pool_of
from ...common.envelope import envelope
from ..auth.guards import require_permission
from ..auth.principal import AuthenticatedUser
from .dto import CreateAgentRequest, UpdateAgentRequest, VersionRequest
from .service import AgentService

router = APIRouter()


def _service(request: Request) -> AgentService:
    return AgentService(pool_of(request), logger_of(request))


@router.get("/workspaces/{workspace_id}/agents")
async def list_agents(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("agent:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).list_agents(principal, str(workspace_id)))


@router.post("/workspaces/{workspace_id}/agents", status_code=201)
async def create_agent(
    workspace_id: uuid.UUID,
    body: CreateAgentRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("agent:manage"))],
) -> dict[str, Any]:
    return envelope(await _service(request).create_agent(principal, str(workspace_id), body))


@router.get("/agents/{agent_id}")
async def get_agent(
    agent_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("agent:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).get_agent(principal, str(agent_id)))


@router.patch("/agents/{agent_id}")
async def update_agent(
    agent_id: uuid.UUID,
    body: UpdateAgentRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("agent:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).update_agent(principal, str(agent_id), body)
    )


@router.post("/agents/{agent_id}/versions", status_code=201)
async def create_version(
    agent_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("agent:manage"))],
) -> dict[str, Any]:
    return envelope(await _service(request).create_version(principal, str(agent_id)))


@router.get("/agents/{agent_id}/versions")
async def list_versions(
    agent_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("agent:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).list_versions(principal, str(agent_id)))


@router.post("/agents/{agent_id}/publish")
async def publish_agent(
    agent_id: uuid.UUID,
    body: VersionRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("agent:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).publish(principal, str(agent_id), str(body.version_id))
    )


@router.post("/agents/{agent_id}/rollback")
async def rollback_agent(
    agent_id: uuid.UUID,
    body: VersionRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("agent:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).rollback(principal, str(agent_id), str(body.version_id))
    )
