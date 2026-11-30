from __future__ import annotations

import uuid
from typing import Any
from urllib.parse import urlparse

from psycopg.errors import UniqueViolation
from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..audit.service import AuditService
from ..auth.principal import AuthenticatedUser
from ..channel_mapping.secrets import SecretStore, SecretStoreError
from .repositories import ModelConfigsRepository, ModelProvidersRepository

PROVIDER_KINDS = {"anthropic", "openai"}


class ModelConfigService:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        secret_store: SecretStore | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._secret_store = secret_store
        self._audit = AuditService(pool, logger)

    async def list_providers(
        self, principal: AuthenticatedUser
    ) -> list[dict[str, Any]]:
        self._require_platform(principal)
        async with tenant_context(self._pool, None) as conn:
            providers = await ModelProvidersRepository(conn).list_all()
        return [provider.to_dict() for provider in providers]

    async def create_provider(
        self,
        principal: AuthenticatedUser,
        *,
        name: str,
        kind: str,
        base_url: str,
        api_key: str,
    ) -> dict[str, Any]:
        self._require_platform(principal)
        if kind not in PROVIDER_KINDS:
            raise AppError(400, "PARAM_INVALID", "kind must be anthropic or openai")
        _validate_base_url(base_url)
        store = self._store()
        provider_id = str(uuid.uuid4())
        ciphertext = store.encrypt(
            scope="model_provider", ref_key=provider_id, plaintext=api_key
        )
        try:
            async with tenant_context(self._pool, None) as conn:
                provider = await ModelProvidersRepository(conn).create(
                    provider_id=provider_id,
                    name=name,
                    kind=kind,
                    base_url=base_url.rstrip("/"),
                    api_key_ciphertext=ciphertext,
                    api_key_mask=_mask(api_key),
                    created_by=principal.user_id,
                )
        except UniqueViolation as exc:
            raise AppError(409, "RESOURCE_CONFLICT", "provider name already exists") from exc
        await self._audit.record(
            actor_type="user",
            actor_id=principal.user_id,
            action="model.provider.create",
            resource_type="model_provider",
            decision="allow",
            details={"providerId": provider.id, "name": provider.name},
        )
        return provider.to_dict()

    async def list_configs(self, principal: AuthenticatedUser) -> list[dict[str, Any]]:
        self._require_platform(principal)
        async with tenant_context(self._pool, None) as conn:
            configs = await ModelConfigsRepository(conn).list_all()
        return [config.to_dict() for config in configs]

    async def create_config(
        self,
        principal: AuthenticatedUser,
        *,
        name: str,
        provider_id: str,
        model_name: str,
        temperature: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        self._require_platform(principal)
        try:
            provider_uuid = str(uuid.UUID(provider_id))
        except ValueError as exc:
            raise AppError(400, "PARAM_INVALID", "providerId must be a UUID") from exc
        try:
            async with tenant_context(self._pool, None) as conn:
                provider = await ModelProvidersRepository(conn).find_active(
                    provider_uuid
                )
                if provider is None:
                    raise AppError(
                        400, "PARAM_INVALID", "provider does not exist or is disabled"
                    )
                config = await ModelConfigsRepository(conn).create(
                    config_id=str(uuid.uuid4()),
                    name=name,
                    provider_id=provider_uuid,
                    model_name=model_name,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    created_by=principal.user_id,
                )
        except UniqueViolation as exc:
            raise AppError(409, "RESOURCE_CONFLICT", "config name already exists") from exc
        await self._audit.record(
            actor_type="user",
            actor_id=principal.user_id,
            action="model.config.create",
            resource_type="model_config",
            decision="allow",
            details={
                "configId": config.id,
                "name": config.name,
                "providerId": config.provider_id,
            },
        )
        return config.to_dict()

    def _require_platform(self, principal: AuthenticatedUser) -> None:
        if principal.scope != "platform":
            raise AppError(403, "AUTH_FORBIDDEN", "platform scope required")

    def _store(self) -> SecretStore:
        if self._secret_store is None:
            try:
                self._secret_store = SecretStore.from_config(
                    self._settings.secret_encryption_key
                )
            except SecretStoreError as exc:
                raise AppError(
                    503, "SYS_DEPENDENCY_UNAVAILABLE", "secret store unavailable"
                ) from exc
        if self._secret_store is None:
            raise AppError(
                503, "SYS_DEPENDENCY_UNAVAILABLE", "secret store unavailable"
            )
        return self._secret_store


def _validate_base_url(raw: str) -> None:
    parsed = urlparse(raw)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise AppError(400, "PARAM_INVALID", "baseUrl must be an http(s) URL")
    try:
        _ = parsed.port
    except ValueError as exc:
        raise AppError(400, "PARAM_INVALID", "baseUrl has an invalid port") from exc


def _mask(secret: str) -> str:
    if len(secret) <= 4:
        return "****"
    return "****" + secret[-4:]
