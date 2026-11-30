from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile

from ...common.dependencies import logger_of, pool_of, settings_of
from ...common.envelope import envelope
from ..auth.guards import require_permission
from ..auth.principal import AuthenticatedUser
from .dto import CreateKnowledgeBaseRequest, PublishKnowledgeBaseRequest
from .service import KnowledgeService

router = APIRouter()


def _service(request: Request) -> KnowledgeService:
    return KnowledgeService(pool_of(request), settings_of(request), logger_of(request))


@router.get("/workspaces/{workspace_id}/knowledge-bases")
async def list_knowledge_bases(
    workspace_id: uuid.UUID,
    request: Request,
    principal: Annotated[
        AuthenticatedUser, Depends(require_permission("knowledge:read"))
    ],
) -> dict[str, Any]:
    return envelope(await _service(request).list_kbs(principal, str(workspace_id)))


@router.post("/workspaces/{workspace_id}/knowledge-bases", status_code=201)
async def create_knowledge_base(
    workspace_id: uuid.UUID,
    body: CreateKnowledgeBaseRequest,
    request: Request,
    principal: Annotated[
        AuthenticatedUser, Depends(require_permission("knowledge:manage"))
    ],
) -> dict[str, Any]:
    return envelope(
        await _service(request).create_kb(principal, str(workspace_id), body.name)
    )


@router.post("/kb/{kb_id}/documents", status_code=201)
async def create_document(
    kb_id: uuid.UUID,
    request: Request,
    principal: Annotated[
        AuthenticatedUser, Depends(require_permission("knowledge:manage"))
    ],
    file: Annotated[UploadFile | None, File()] = None,
    url: Annotated[str | None, Form()] = None,
    name: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    service = _service(request)
    if file is not None:
        content = await file.read()
        return envelope(
            await service.ingest_file(
                principal, str(kb_id), filename=file.filename or "upload", content=content
            )
        )
    if url:
        return envelope(await service.ingest_url(principal, str(kb_id), url=url, name=name))
    from ...common.errors import AppError

    raise AppError(400, "PARAM_INVALID", "either file or url is required")


@router.get("/kb/{kb_id}/documents")
async def list_documents(
    kb_id: uuid.UUID,
    request: Request,
    principal: Annotated[
        AuthenticatedUser, Depends(require_permission("knowledge:read"))
    ],
) -> dict[str, Any]:
    return envelope(await _service(request).list_documents(principal, str(kb_id)))


@router.get("/documents/{document_id}/versions")
async def list_document_versions(
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[
        AuthenticatedUser, Depends(require_permission("knowledge:read"))
    ],
) -> dict[str, Any]:
    return envelope(
        await _service(request).list_versions(principal, str(document_id))
    )


@router.get("/kb/{kb_id}/versions")
async def list_kb_versions(
    kb_id: uuid.UUID,
    request: Request,
    principal: Annotated[
        AuthenticatedUser, Depends(require_permission("knowledge:read"))
    ],
) -> dict[str, Any]:
    return envelope(
        await _service(request).list_kb_versions(principal, str(kb_id))
    )


@router.post("/kb/{kb_id}/publish", status_code=201)
async def publish_knowledge_base(
    kb_id: uuid.UUID,
    body: PublishKnowledgeBaseRequest,
    request: Request,
    principal: Annotated[
        AuthenticatedUser, Depends(require_permission("knowledge:manage"))
    ],
) -> dict[str, Any]:
    version_ids = (
        None
        if body.document_version_ids is None
        else [str(item) for item in body.document_version_ids]
    )
    return envelope(
        await _service(request).publish(principal, str(kb_id), version_ids)
    )
