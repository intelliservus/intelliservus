from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from ...common.dependencies import logger_of, pool_of, settings_of
from ...common.envelope import envelope
from ..auth.guards import require_permission
from ..auth.principal import AuthenticatedUser
from .dto import (
    ApprovalDecisionRequest,
    ApprovalRejectionRequest,
    CreateCredentialRequest,
    CreateToolRequest,
    CreateToolVersionRequest,
    ToolTestRequest,
)
from .service import ToolingService

router = APIRouter()


def _service(request: Request) -> ToolingService:
    return ToolingService(pool_of(request), settings_of(request), logger_of(request))


@router.get("/workspaces/{workspace_id}/tools")
async def list_tools(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).list_tools(principal, str(workspace_id)))


@router.post("/workspaces/{workspace_id}/tools", status_code=201)
async def create_tool(
    workspace_id: uuid.UUID,
    body: CreateToolRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).create_tool(
            principal,
            str(workspace_id),
            name=body.name,
            description=body.description,
        )
    )


@router.post("/tools/{tool_id}/versions", status_code=201)
async def create_tool_version(
    tool_id: uuid.UUID,
    body: CreateToolVersionRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:manage"))],
) -> dict[str, Any]:
    return envelope(await _service(request).create_version(principal, str(tool_id), body))


@router.get("/tools/{tool_id}/versions")
async def list_tool_versions(
    tool_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).list_versions(principal, str(tool_id)))


@router.get("/tools/{tool_id}/executions")
async def list_tool_executions(
    tool_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:read"))],
    limit: int = 20,
    cursor: str | None = None,
    state: str | None = None,
) -> dict[str, Any]:
    return envelope(
        await _service(request).list_executions(
            principal,
            str(tool_id),
            limit=limit,
            cursor=cursor,
            state=state,
        )
    )


@router.post("/tools/{tool_id}/test")
async def test_tool(
    tool_id: uuid.UUID,
    body: ToolTestRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:manage"))],
) -> dict[str, Any]:
    return envelope(await _service(request).test_tool(principal, str(tool_id), body))


@router.get("/workspaces/{workspace_id}/tool-approvals")
async def list_tool_approvals(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:read"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).list_approvals(principal, str(workspace_id))
    )


@router.post("/tools/executions/{execution_id}/approve")
async def approve_tool_execution(
    execution_id: uuid.UUID,
    body: ApprovalDecisionRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:approve"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).approve_execution(
            principal, str(execution_id), body.note
        )
    )


@router.post("/tools/executions/{execution_id}/reject")
async def reject_tool_execution(
    execution_id: uuid.UUID,
    body: ApprovalRejectionRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:approve"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).reject_execution(
            principal, str(execution_id), body.reason
        )
    )


@router.get("/tools/{tool_id}/credentials")
async def list_credentials(
    tool_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).list_credentials(principal, str(tool_id)))


@router.post("/tools/{tool_id}/credentials", status_code=201)
async def create_credential(
    tool_id: uuid.UUID,
    body: CreateCredentialRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:manage"))],
) -> dict[str, Any]:
    return envelope(await _service(request).create_credential(principal, str(tool_id), body))


@router.delete("/tools/{tool_id}/credentials/{credential_id}", status_code=204)
async def revoke_credential(
    tool_id: uuid.UUID,
    credential_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("tool:manage"))],
) -> Response:
    await _service(request).revoke_credential(principal, str(tool_id), str(credential_id))
    return Response(status_code=204)
