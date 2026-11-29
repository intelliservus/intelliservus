from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from ...common.dependencies import logger_of, pool_of, settings_of
from ...common.envelope import envelope
from ..auth.guards import require_permission
from ..auth.principal import AuthenticatedUser
from .dto import HandoffRequest, HandoffSettingsRequest
from .service import HandoffService

router = APIRouter()


def _service(request: Request) -> HandoffService:
    return HandoffService(pool_of(request), settings_of(request), logger_of(request))


@router.post("/conversations/{conversation_id}/handoff", status_code=201)
async def request_handoff(
    conversation_id: uuid.UUID,
    body: HandoffRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("handoff:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).request_for_conversation(
            principal,
            str(conversation_id),
            reason=body.reason,
            summary=body.summary,
        )
    )


@router.get("/workspaces/{workspace_id}/handoffs")
async def list_handoffs(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("handoff:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).list_handoffs(principal, str(workspace_id)))


@router.get("/workspaces/{workspace_id}/handoff-settings")
async def get_handoff_settings(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("handoff:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).get_settings(principal, str(workspace_id)))


@router.put("/workspaces/{workspace_id}/handoff-settings")
async def put_handoff_settings(
    workspace_id: uuid.UUID,
    body: HandoffSettingsRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("handoff:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).put_settings(principal, str(workspace_id), body)
    )


@router.get("/workspaces/{workspace_id}/offline-messages")
async def list_offline_messages(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("handoff:read"))],
    status: str = "pending",
) -> dict[str, Any]:
    return envelope(
        await _service(request).list_offline(principal, str(workspace_id), status)
    )


@router.post("/offline-messages/{message_id}/claim")
async def claim_offline_message(
    message_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("handoff:manage"))],
) -> dict[str, Any]:
    service = _service(request)
    workspace_id = await service.workspace_of_offline(principal, str(message_id))
    return envelope(
        await service.claim_offline(principal, workspace_id, str(message_id))
    )


@router.post("/offline-messages/{message_id}/close", status_code=204)
async def close_offline_message(
    message_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("handoff:manage"))],
) -> Response:
    service = _service(request)
    workspace_id = await service.workspace_of_offline(principal, str(message_id))
    await service.close_offline(principal, workspace_id, str(message_id))
    return Response(status_code=204)

