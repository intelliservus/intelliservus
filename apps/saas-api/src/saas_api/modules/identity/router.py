from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from ...common.dependencies import logger_of, pool_of, settings_of
from ...common.envelope import envelope
from ..auth.guards import require_permission
from ..auth.principal import AuthenticatedUser
from .dto import (
    EnterpriseRevokeRequest,
    EnterpriseVerifyRequest,
    IdentityConfigRequest,
    T3ChallengeRequest,
    T3VerifyRequest,
    WidgetVerifyRequest,
)
from .service import IdentityService

router = APIRouter()


def _service(request: Request) -> IdentityService:
    return IdentityService(pool_of(request), settings_of(request), logger_of(request))


@router.post("/identity/widget/verify")
async def widget_verify(body: WidgetVerifyRequest, request: Request) -> dict[str, Any]:
    return envelope(await _service(request).widget_verify(body))


@router.post("/identity/enterprise/verify")
async def enterprise_verify(
    body: EnterpriseVerifyRequest, request: Request
) -> dict[str, Any]:
    return envelope(await _service(request).enterprise_verify(body))


@router.post("/identity/enterprise/revoke")
async def enterprise_revoke(
    body: EnterpriseRevokeRequest, request: Request
) -> dict[str, Any]:
    return envelope(await _service(request).enterprise_revoke(body))


@router.post("/identity/t3/challenge")
async def t3_challenge(body: T3ChallengeRequest, request: Request) -> dict[str, Any]:
    return envelope(await _service(request).t3_challenge(body))


@router.post("/identity/t3/verify")
async def t3_verify(body: T3VerifyRequest, request: Request) -> dict[str, Any]:
    return envelope(await _service(request).t3_verify(body))


@router.get("/workspaces/{workspace_id}/identity-config")
async def get_identity_config(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("identity:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).get_config(principal, str(workspace_id)))


@router.put("/workspaces/{workspace_id}/identity-config")
async def put_identity_config(
    workspace_id: uuid.UUID,
    body: IdentityConfigRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("identity:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).put_config(principal, str(workspace_id), body)
    )


@router.get("/workspaces/{workspace_id}/identity-links")
async def list_identity_links(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("identity:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).list_links(principal, str(workspace_id)))


@router.delete("/workspaces/{workspace_id}/identity-links/{link_id}", status_code=204)
async def revoke_identity_link(
    workspace_id: uuid.UUID,
    link_id: uuid.UUID,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("identity:manage"))],
) -> Response:
    await _service(request).revoke_link(principal, str(workspace_id), str(link_id))
    return Response(status_code=204)
