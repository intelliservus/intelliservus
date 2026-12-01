from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from ...common.dependencies import logger_of, pool_of, settings_of
from ...common.envelope import envelope
from ..auth.guards import require_permission
from ..auth.principal import AuthenticatedUser
from .delivery import DraftService
from .dto import ConfirmDraftRequest, RejectDraftRequest
from .service import AgentRunService

router = APIRouter()


@router.get("/workspaces/{workspace_id}/agent-runs")
async def list_agent_runs(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("run:read"))],
    limit: int = 20,
    cursor: str | None = None,
    conversation_id: uuid.UUID | None = None,
    state: str | None = None,
) -> dict[str, Any]:
    service = AgentRunService(
        pool_of(request), settings_of(request), logger_of(request)
    )
    return envelope(
        await service.list_runs(
            principal,
            str(workspace_id),
            limit=limit,
            cursor=cursor,
            conversation_id=None if conversation_id is None else str(conversation_id),
            state=state,
        )
    )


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


def _drafts(request: Request) -> DraftService:
    return DraftService(pool_of(request), settings_of(request), logger_of(request))


@router.get("/agent-runs/{run_id}/trace")
async def get_agent_run_trace(
    run_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("run:read"))],
) -> dict[str, Any]:
    service = AgentRunService(
        pool_of(request), settings_of(request), logger_of(request)
    )
    return envelope(await service.get_run_trace(principal, str(run_id)))


@router.get("/agent-runs/{run_id}/draft")
async def get_run_draft(
    run_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("run:read"))],
) -> dict[str, Any]:
    return envelope(await _drafts(request).get_for_run(principal, str(run_id)))


@router.get("/workspaces/{workspace_id}/reply-drafts")
async def list_workspace_drafts(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("run:read"))],
    limit: int = 20,
    cursor: str | None = None,
    state: str | None = None,
) -> dict[str, Any]:
    return envelope(
        await _drafts(request).list_for_workspace(
            principal,
            str(workspace_id),
            limit=limit,
            cursor=cursor,
            state=state,
        )
    )


@router.get("/conversations/{conversation_id}/drafts")
async def list_conversation_drafts(
    conversation_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("run:read"))],
) -> dict[str, Any]:
    return envelope(
        await _drafts(request).list_for_conversation(principal, str(conversation_id))
    )


@router.post("/drafts/{draft_id}/confirm")
async def confirm_draft(
    draft_id: uuid.UUID,
    body: ConfirmDraftRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("run:confirm"))],
) -> dict[str, Any]:
    draft = await _drafts(request).confirm(
        principal, str(draft_id), content=body.content
    )
    return envelope(draft.to_dict())


@router.post("/drafts/{draft_id}/reject")
async def reject_draft(
    draft_id: uuid.UUID,
    body: RejectDraftRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("run:confirm"))],
) -> dict[str, Any]:
    draft = await _drafts(request).reject(principal, str(draft_id), body.reason)
    return envelope(draft.to_dict())


@router.post("/agent-runs/{run_id}/cancel", status_code=204)
async def cancel_agent_run(
    run_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("run:cancel"))],
) -> Response:
    service = AgentRunService(
        pool_of(request), settings_of(request), logger_of(request)
    )
    await service.cancel_run(principal, str(run_id))
    return Response(status_code=204)
