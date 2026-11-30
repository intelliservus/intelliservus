from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from ...common.dependencies import logger_of, pool_of, settings_of
from ...common.envelope import envelope
from ..auth.guards import require_permission
from ..auth.principal import AuthenticatedUser
from .config_dto import CreateModelConfigRequest, CreateProviderRequest
from .config_service import ModelConfigService

router = APIRouter()


def _service(request: Request) -> ModelConfigService:
    return ModelConfigService(
        pool_of(request), settings_of(request), logger_of(request)
    )


@router.get("/model-providers")
async def list_model_providers(
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("model:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).list_providers(principal))


@router.post("/model-providers", status_code=201)
async def create_model_provider(
    body: CreateProviderRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("model:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).create_provider(
            principal,
            name=body.name,
            kind=body.kind,
            base_url=body.baseUrl,
            api_key=body.apiKey,
        )
    )


@router.get("/model-configs")
async def list_model_configs(
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("model:read"))],
) -> dict[str, Any]:
    return envelope(await _service(request).list_configs(principal))


@router.post("/model-configs", status_code=201)
async def create_model_config(
    body: CreateModelConfigRequest,
    request: Request,
    principal: Annotated[AuthenticatedUser, Depends(require_permission("model:manage"))],
) -> dict[str, Any]:
    return envelope(
        await _service(request).create_config(
            principal,
            name=body.name,
            provider_id=str(body.providerId),
            model_name=body.modelName,
            temperature=body.temperature,
            max_tokens=body.maxTokens,
        )
    )
