from __future__ import annotations

import asyncio
import hashlib
import hmac
import socket
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..audit.service import AuditService
from ..channel_mapping.repositories import ChannelsRepository
from ..channel_mapping.secrets import SecretStore, SecretStoreError
from ..outbound.addresses import is_public_address as _is_public_address
from ..support_adapter.repositories import (
    ContactRecord,
    ContactsRepository,
    ConversationsRepository,
)
from ..tooling.identity import IdentityContext, IdentityDecision
from .errors import IdentityError
from .repositories import (
    LEVEL_ORDER,
    ActiveIdentity,
    CustomerIdentitiesRepository,
    IdentityCredentialsRepository,
    LinkRecord,
    LinksRepository,
    T3GrantsRepository,
    TrustConfigsRepository,
    VerificationsRepository,
)

MAX_LINK_HOURS = 24


@dataclass(frozen=True)
class VerifiedIdentity:
    customer_id: str
    level: str
    resources: tuple[str, ...]
    jti: str | None
    expires_at: datetime
    issuer: str = ""
    audience: str = ""
    scope: str = ""
    issued_at: datetime | None = None


class IdentityService:
    """客户身份核心：联系人解析、绑定写入与工具端口判定。"""

    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        enterprise_verifier: Any | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._audit = AuditService(pool, logger)
        self._enterprise_verifier = enterprise_verifier

    # --- 联系人解析 -----------------------------------------------------------

    async def resolve_contact(
        self,
        tenant_id: str,
        workspace_id: str,
        *,
        conversation_id: str | None = None,
        contact_id: str | None = None,
        channel_id: str | None = None,
        external_contact_id: str | None = None,
    ) -> ContactRecord | None:
        async with tenant_context(self._pool, tenant_id) as conn:
            return await resolve_contact_in(
                conn,
                workspace_id,
                conversation_id=conversation_id,
                contact_id=contact_id,
                channel_id=channel_id,
                external_contact_id=external_contact_id,
            )

    # --- 绑定写入 -------------------------------------------------------------

    async def record_verified_identity(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        contact_id: str,
        identity: VerifiedIdentity,
        source: str,
    ) -> LinkRecord:
        now = datetime.now(UTC)
        expires_at = min(identity.expires_at, now + timedelta(hours=MAX_LINK_HOURS))
        async with tenant_context(self._pool, tenant_id) as conn:
            if identity.jti is not None:
                inserted = await IdentityCredentialsRepository(conn).insert(
                    jti=identity.jti,
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    customer_id=identity.customer_id,
                    issuer=identity.issuer,
                    audience=identity.audience,
                    scope=identity.scope,
                    auth_level=identity.level.lower(),
                    resources=list(identity.resources),
                    issued_at=identity.issued_at or now,
                    expires_at=identity.expires_at,
                )
                if not inserted:
                    raise IdentityError(
                        "IDENTITY_CREDENTIAL_INVALID", "credential already used"
                    )
            customer = await CustomerIdentitiesRepository(conn).get_or_create(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                customer_id=identity.customer_id,
                trust_level=identity.level,
            )
            link = await LinksRepository(conn).upsert(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                contact_id=contact_id,
                customer_identity_id=customer.id,
                source=source,
                credential_jti=identity.jti,
                verified_at=datetime.now(UTC),
                expires_at=expires_at,
            )
        await self._audit.record(
            actor_type="customer",
            actor_id=None,
            action="identity.verify",
            resource_type="identity",
            decision="allow",
            tenant_id=tenant_id,
            details={
                "customerId": identity.customer_id,
                "source": source,
                "level": identity.level,
                "jti": identity.jti,
                "linkId": link.id,
            },
        )
        return link

    # --- 身份配置 -------------------------------------------------------------

    async def get_config(
        self, principal: Any, workspace_id: str
    ) -> dict[str, Any]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            issuers = await TrustConfigsRepository(conn).list_active(workspace_id)
            channels = await ChannelsRepository(conn).list_for_workspace(workspace_id)
            configured = await _widget_channels(conn, [channel.id for channel in channels])
        return {
            "issuers": [issuer.to_dict() for issuer in issuers],
            "widgetSecrets": [
                {"channelId": channel_id, "configured": channel_id in configured}
                for channel_id in [channel.id for channel in channels]
            ],
        }

    async def put_config(
        self, principal: Any, workspace_id: str, body: Any
    ) -> dict[str, Any]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        for issuer in body.issuers:
            await _validate_jwks_url(issuer.jwks_url)

        store = self._store()
        async with tenant_context(self._pool, tenant_id) as conn:
            repo = TrustConfigsRepository(conn)
            existing = await repo.list_active(workspace_id)
            requested = {item.issuer for item in body.issuers}
            for issuer in body.issuers:
                await repo.upsert(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    issuer=issuer.issuer,
                    jwks_url=issuer.jwks_url,
                    algorithms=list(issuer.algorithms),
                )
            for config in existing:
                if config.issuer not in requested:
                    await repo.disable(workspace_id, config.issuer)

            channels = ChannelsRepository(conn)
            for item in body.widget_secrets:
                channel = await channels.find_by_id(str(item.channel_id))
                if channel is None or channel.workspace_id != workspace_id:
                    raise AppError(404, "RESOURCE_NOT_FOUND", "channel not found")
                ciphertext = store.encrypt(
                    scope="widget_hmac",
                    ref_key=channel.id,
                    plaintext=item.secret,
                )
                await _save_widget_secret(conn, channel.id, ciphertext)
        return await self.get_config(principal, workspace_id)

    def _verifier(self) -> Any:
        if self._enterprise_verifier is None:
            from .enterprise import EnterpriseVerifier

            self._enterprise_verifier = EnterpriseVerifier(
                self._pool, self._settings, self._logger
            )
        return self._enterprise_verifier

    def _store(self) -> SecretStore:
        try:
            store = SecretStore.from_config(self._settings.secret_encryption_key)
        except SecretStoreError as exc:
            raise AppError(503, "SYS_DEPENDENCY_UNAVAILABLE", str(exc)) from exc
        if store is None:
            raise AppError(
                503, "SYS_DEPENDENCY_UNAVAILABLE", "SECRET_ENCRYPTION_KEY is not configured"
            )
        return store

    async def _tenant_of(self, principal: Any, workspace_id: str) -> str:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        from ..tenant.repositories import WorkspacesRepository

        async with tenant_context(self._pool, scope) as conn:
            workspace = await WorkspacesRepository(conn).find_by_id(workspace_id)
        if workspace is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "workspace not found")
        return workspace.tenant_id

    # --- 验证入口 -------------------------------------------------------------

    async def widget_verify(self, body: Any) -> dict[str, Any]:
        workspace_id = str(body.workspace_id)
        tenant_id = await self.workspace_tenant(workspace_id)
        channel_id = str(body.channel_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            channel = await ChannelsRepository(conn).find_by_id(channel_id)
            if channel is None or channel.workspace_id != workspace_id:
                raise AppError(404, "RESOURCE_NOT_FOUND", "channel not found")
            secret = await load_widget_secret(conn, channel_id, self._store())
        if secret is None:
            await self._audit_deny(tenant_id, "identity.widget", "missing_secret")
            raise AppError(403, "IDENTITY_CREDENTIAL_INVALID", "identity verification failed")

        now = int(datetime.now(UTC).timestamp())
        window = self._settings.identity_widget_window_seconds
        if abs(now - int(body.timestamp)) > window:
            await self._audit_deny(tenant_id, "identity.widget", "stale_timestamp")
            raise AppError(403, "IDENTITY_CREDENTIAL_INVALID", "identity verification failed")
        message = f"{body.identifier}.{body.timestamp}"
        expected = hmac.new(
            secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, body.signature.strip().lower()):
            await self._audit_deny(tenant_id, "identity.widget", "bad_signature")
            raise AppError(403, "IDENTITY_CREDENTIAL_INVALID", "identity verification failed")

        async with tenant_context(self._pool, tenant_id) as conn:
            consumed = await VerificationsRepository(conn).consume(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                kind="widget",
                nonce=body.nonce,
                subject=body.identifier,
            )
            if not consumed:
                await self._audit_deny(tenant_id, "identity.widget", "replayed_nonce")
                raise AppError(
                    403, "IDENTITY_CREDENTIAL_INVALID", "identity verification failed"
                )
            contact_id = await ContactsRepository(conn).ensure(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                channel_id=channel_id,
                external_contact_id=body.external_contact_id,
                identifiers={"identifier": body.identifier},
            )
        link = await self.record_verified_identity(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            contact_id=contact_id,
            source="widget_hmac",
            identity=VerifiedIdentity(
                customer_id=body.identifier,
                level="T1",
                resources=(),
                jti=None,
                expires_at=datetime.now(UTC) + timedelta(hours=MAX_LINK_HOURS),
            ),
        )
        return _public_link(link, "T1")

    async def enterprise_verify(self, body: Any) -> dict[str, Any]:
        workspace_id = str(body.workspace_id)
        tenant_id = await self.workspace_tenant(workspace_id)
        contact = await self.resolve_contact(
            tenant_id,
            workspace_id,
            conversation_id=None if body.conversation_id is None else str(body.conversation_id),
            contact_id=None if body.contact_id is None else str(body.contact_id),
            channel_id=None if body.channel_id is None else str(body.channel_id),
            external_contact_id=body.external_contact_id,
        )
        if contact is None:
            await self._audit_deny(tenant_id, "identity.enterprise", "contact_missing")
            raise AppError(403, "IDENTITY_CREDENTIAL_INVALID", "identity verification failed")
        verifier = self._verifier()
        try:
            claims = await verifier.verify(tenant_id, workspace_id, body.credential)
        except IdentityError as exc:
            await self._audit_deny(tenant_id, "identity.enterprise", "invalid_credential")
            raise AppError(403, exc.code, "identity verification failed") from exc
        try:
            link = await self.record_verified_identity(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                contact_id=contact.id,
                source="enterprise_sso",
                identity=VerifiedIdentity(
                    customer_id=claims.customer_id,
                    level=claims.level,
                    resources=claims.resources,
                    jti=claims.jti,
                    expires_at=claims.expires_at,
                    issuer=claims.issuer,
                    audience=claims.audience,
                    scope=claims.scope,
                    issued_at=claims.issued_at,
                ),
            )
        except IdentityError as exc:
            await self._audit_deny(tenant_id, "identity.enterprise", "replayed_jti")
            raise AppError(403, exc.code, "identity verification failed") from exc
        return _public_link(link, claims.level)

    async def enterprise_revoke(self, body: Any) -> dict[str, Any]:
        workspace_id = str(body.workspace_id)
        tenant_id = await self.workspace_tenant(workspace_id)
        verifier = self._verifier()
        try:
            claims = await verifier.verify_revocation(
                tenant_id, workspace_id, body.credential
            )
        except IdentityError as exc:
            await self._audit_deny(tenant_id, "identity.revoke", "invalid_credential")
            raise AppError(403, exc.code, "identity verification failed") from exc
        async with tenant_context(self._pool, tenant_id) as conn:
            await LinksRepository(conn).revoke_for_customer(
                tenant_id, workspace_id, claims.customer_id
            )
            await IdentityCredentialsRepository(conn).revoke_for_customer(
                tenant_id, workspace_id, claims.customer_id
            )
        await self._audit.record(
            actor_type="customer",
            actor_id=None,
            action="identity.revoke",
            resource_type="identity",
            decision="deny",
            tenant_id=tenant_id,
            details={
                "customerId": claims.customer_id,
                "source": "enterprise",
                "issuer": claims.issuer,
            },
        )
        return {"revoked": True}

    async def list_links(self, principal: Any, workspace_id: str) -> list[dict[str, Any]]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            links = await LinksRepository(conn).list_for_workspace(workspace_id)
        return [link.to_dict() for link in links]

    async def revoke_link(self, principal: Any, workspace_id: str, link_id: str) -> None:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            link = await LinksRepository(conn).find_by_id(link_id)
            if link is None or link.workspace_id != workspace_id:
                raise AppError(404, "RESOURCE_NOT_FOUND", "identity link not found")
            await LinksRepository(conn).revoke(link_id)
        await self._audit.record(
            actor_type="user",
            actor_id=getattr(principal, "user_id", None),
            action="identity.link.revoke",
            resource_type="identity",
            decision="deny",
            tenant_id=tenant_id,
            details={"linkId": link_id},
        )

    async def t3_challenge(self, body: Any) -> dict[str, Any]:
        from .t3 import T3Service

        workspace_id = str(body.workspace_id)
        tenant_id = await self.workspace_tenant(workspace_id)
        try:
            return await T3Service(
                self._pool, self._settings, self._logger
            ).create_challenge(
                tenant_id, workspace_id, str(body.conversation_id)
            )
        except IdentityError as exc:
            await self._audit_deny(tenant_id, "identity.t3.challenge", "insufficient")
            raise AppError(403, exc.code, "identity verification failed") from exc

    async def t3_verify(self, body: Any) -> dict[str, Any]:
        from .t3 import T3Service

        workspace_id = str(body.workspace_id)
        tenant_id = await self.workspace_tenant(workspace_id)
        try:
            return await T3Service(
                self._pool, self._settings, self._logger
            ).verify(
                tenant_id, workspace_id, str(body.conversation_id), body.code
            )
        except IdentityError as exc:
            await self._audit_deny(tenant_id, "identity.t3.verify", "invalid")
            raise AppError(403, exc.code, "identity verification failed") from exc

    async def workspace_tenant(self, workspace_id: str) -> str:
        from ..tenant.repositories import WorkspacesRepository

        async with tenant_context(self._pool, None) as conn:
            workspace = await WorkspacesRepository(conn).find_by_id(workspace_id)
        if workspace is None:
            raise AppError(403, "IDENTITY_CREDENTIAL_INVALID", "identity verification failed")
        return workspace.tenant_id

    async def _audit_deny(self, tenant_id: str, action: str, reason: str) -> None:
        await self._audit.record(
            actor_type="customer",
            actor_id=None,
            action=action,
            resource_type="identity",
            decision="deny",
            tenant_id=tenant_id,
            details={"reason": reason},
        )

    # --- 工具端口 -------------------------------------------------------------

    async def check_identity(self, context: IdentityContext) -> IdentityDecision:
        required = context.identity_level
        if required is None or required == "T0":
            return IdentityDecision.allow()
        identities = await self._active_identities(context)
        if required == "T3":
            if not identities or LEVEL_ORDER.get(identities[0].trust_level, 0) < 2:
                return IdentityDecision.deny("IDENTITY_INSUFFICIENT")
            contact = await self.resolve_contact(
                context.tenant_id,
                context.workspace_id,
                conversation_id=context.conversation_id,
            )
            if contact is None:
                return IdentityDecision.deny("IDENTITY_INSUFFICIENT")
            async with tenant_context(self._pool, context.tenant_id) as conn:
                grant = await T3GrantsRepository(conn).active_for_contact(
                    context.tenant_id, context.workspace_id, contact.id
                )
            if grant is None:
                return IdentityDecision.deny("IDENTITY_INSUFFICIENT")
            return IdentityDecision.allow()
        if not identities:
            return IdentityDecision.deny("IDENTITY_INSUFFICIENT")
        level = identities[0].trust_level
        if LEVEL_ORDER.get(level, 0) >= LEVEL_ORDER.get(required, 99):
            return IdentityDecision.allow()
        return IdentityDecision.deny("IDENTITY_INSUFFICIENT")

    async def check_ownership(self, context: IdentityContext) -> IdentityDecision:
        if not context.ownership_required:
            return IdentityDecision.allow()
        if not context.resource_ref:
            return IdentityDecision.deny("RESOURCE_NOT_OWNED")
        identities = await self._active_identities(context)
        for identity in identities:
            if identity.source == "enterprise_sso" and context.resource_ref in identity.resources:
                return IdentityDecision.allow()
        return IdentityDecision.deny("RESOURCE_NOT_OWNED")

    async def _active_identities(self, context: IdentityContext) -> list[ActiveIdentity]:
        contact = await self.resolve_contact(
            context.tenant_id,
            context.workspace_id,
            conversation_id=context.conversation_id,
            contact_id=None,
            channel_id=None,
            external_contact_id=None,
        )
        async with tenant_context(self._pool, context.tenant_id) as conn:
            repo = LinksRepository(conn)
            if contact is not None:
                identities = await repo.active_for_contact(contact.id)
                if identities:
                    return identities
            if context.customer_ref:
                return await repo.active_for_customer(
                    context.tenant_id, context.workspace_id, context.customer_ref
                )
        return []




def _public_link(link: LinkRecord, level: str) -> dict[str, Any]:
    return {
        "linkId": link.id,
        "trustLevel": level,
        "expiresAt": link.expires_at.isoformat(),
    }


async def _widget_channels(conn: AsyncConnection[Any], channel_ids: list[str]) -> set[str]:
    if not channel_ids:
        return set()
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT ref_key FROM integration.secrets
             WHERE scope = 'widget_hmac' AND ref_key = ANY(%s)
            """,
            [channel_ids],
        )
        rows = await cur.fetchall()
    return {str(row[0]) for row in rows}


async def _save_widget_secret(
    conn: AsyncConnection[Any], channel_id: str, ciphertext: bytes
) -> None:
    await conn.execute(
        """
        INSERT INTO integration.secrets (scope, ref_key, ciphertext)
        VALUES ('widget_hmac', %s, %s)
        ON CONFLICT (scope, ref_key) DO UPDATE
           SET previous_ciphertext = integration.secrets.ciphertext,
               ciphertext = EXCLUDED.ciphertext,
               key_version = integration.secrets.key_version + 1,
               rotated_at = now(),
               updated_at = now()
        """,
        [channel_id, ciphertext],
    )


async def load_widget_secret(
    conn: AsyncConnection[Any], channel_id: str, store: SecretStore
) -> str | None:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT ciphertext FROM integration.secrets
             WHERE scope = 'widget_hmac' AND ref_key = %s
            """,
            [channel_id],
        )
        row = await cur.fetchone()
    if row is None:
        return None
    try:
        return store.decrypt(
            scope="widget_hmac", ref_key=channel_id, ciphertext=bytes(row[0])
        )
    except SecretStoreError:
        return None


async def _validate_jwks_url(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.port not in (None, 443):
        raise AppError(400, "PARAM_INVALID", "jwks_url must be https on port 443")
    host = parsed.hostname
    if not host:
        raise AppError(400, "PARAM_INVALID", "jwks_url must include a host")
    try:
        infos = await asyncio.to_thread(
            socket.getaddrinfo, host, 443, type=socket.SOCK_STREAM
        )
    except socket.gaierror as exc:
        raise AppError(400, "PARAM_INVALID", "jwks_url host cannot be resolved") from exc
    addresses = {str(info[4][0]) for info in infos}
    if not addresses or any(
        not _is_public_address(address) for address in addresses
    ):
        raise AppError(400, "PARAM_INVALID", "jwks_url must resolve to public addresses")


async def resolve_contact_in(
    conn: AsyncConnection[Any],
    workspace_id: str,
    *,
    conversation_id: str | None = None,
    contact_id: str | None = None,
    channel_id: str | None = None,
    external_contact_id: str | None = None,
) -> ContactRecord | None:
    contacts = ContactsRepository(conn)
    if contact_id is not None:
        contact = await contacts.find_by_id(contact_id)
        return contact if contact is not None and contact.workspace_id == workspace_id else None
    if conversation_id is not None:
        resolved = await ConversationsRepository(conn).find_contact_id(conversation_id)
        if resolved is not None:
            contact = await contacts.find_by_id(resolved)
            if contact is not None and contact.workspace_id == workspace_id:
                return contact
    if channel_id is not None and external_contact_id is not None:
        contact = await contacts.find_by_external(channel_id, external_contact_id)
        if contact is not None and contact.workspace_id == workspace_id:
            return contact
    return None
