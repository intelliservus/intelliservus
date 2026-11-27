from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from ...common.dependencies import logger_of, pool_of, settings_of
from ...common.envelope import envelope
from ..auth.guards import require_permission
from ..auth.principal import AuthenticatedUser
from .dto import CreateChannelRequest, UpdateChannelRequest
from .service import ChannelService

router = APIRouter()


def _service(request: Request) -> ChannelService:
    return ChannelService(pool_of(request), settings_of(request), logger_of(request))


@router.get("/workspaces/{workspace_id}/channels")
async def list_channels(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("channel:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).list_channels(principal, str(workspace_id)))


@router.post("/workspaces/{workspace_id}/channels", status_code=201)
async def create_channel(
    workspace_id: uuid.UUID,
    body: CreateChannelRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("channel:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).create_channel(principal, str(workspace_id), body)
    )


@router.patch("/channels/{channel_id}")
async def update_channel(
    channel_id: uuid.UUID,
    body: UpdateChannelRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("channel:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).update_channel(principal, str(channel_id), body)
    )
