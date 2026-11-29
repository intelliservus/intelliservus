from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..tooling.outbound import OutboundGateway, RestrictedHttpConnector
from .errors import IdentityError
from .jws import JwksCache, VerifiedClaims, verify_credential
from .repositories import TrustConfigRecord, TrustConfigsRepository


class EnterpriseVerifier:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        outbound: OutboundGateway | None = None,
        jwks: JwksCache | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._outbound = outbound or RestrictedHttpConnector(pool, logger)
        self._jwks = jwks or JwksCache(
            self._outbound,
            logger,
            ttl_seconds=settings.identity_jwks_ttl_seconds,
            max_bytes=settings.identity_jwks_max_bytes,
        )

    async def verify(
        self, tenant_id: str, workspace_id: str, token: str
    ) -> VerifiedClaims:
        configs = await self._configs(workspace_id)
        if not configs:
            raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
        return await verify_credential(
            token,
            configs=configs,
            jwks=self._jwks,
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            audience=self._settings.identity_audience,
        )

    async def verify_revocation(
        self, tenant_id: str, workspace_id: str, token: str
    ) -> VerifiedClaims:
        configs = await self._configs(workspace_id)
        if not configs:
            raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
        return await verify_credential(
            token,
            configs=configs,
            jwks=self._jwks,
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            audience=self._settings.identity_audience,
            required_event="revoke",
            require_level=False,
        )

    async def _configs(self, workspace_id: str) -> list[TrustConfigRecord]:
        async with tenant_context(self._pool, None) as conn:
            return await TrustConfigsRepository(conn).list_active(workspace_id)
