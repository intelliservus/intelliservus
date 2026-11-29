from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.common.config import Settings
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.identity.service import (
    IdentityError,
    IdentityService,
    VerifiedIdentity,
)
from saas_api.modules.support_adapter.repositories import (
    ContactsRepository,
    ConversationsRepository,
)
from saas_api.modules.tooling.identity import IdentityContext
from support import create_tenant, execute, insert_returning

pytestmark = pytest.mark.usefixtures("clean_db")


async def _setup(
    admin_pool: AsyncConnectionPool,
) -> tuple[dict[str, Any], str, str, str]:
    tenant = await create_tenant(admin_pool, "Identity Tenant", suffixes=("a",))
    tenant_id = tenant["tenant_id"]
    workspace_id = tenant["workspace_ids"][0]
    channel_id = str(
        await insert_returning(
            admin_pool,
            """
            INSERT INTO support.channels (tenant_id, workspace_id, inbox_id)
            VALUES (%s, %s, '1') RETURNING id
            """,
            [tenant_id, workspace_id],
        )
    )
    async with tenant_context(admin_pool, tenant_id) as conn:
        contact_id = await ContactsRepository(conn).ensure(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            channel_id=channel_id,
            external_contact_id="contact-1",
        )
        conversation_id = await ConversationsRepository(conn).ensure(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            external_id="5",
            channel_id=channel_id,
        )
        await ConversationsRepository(conn).set_contact(conversation_id, contact_id)
    return tenant, channel_id, contact_id, conversation_id


def _service(admin_pool: AsyncConnectionPool, settings: Settings) -> IdentityService:
    return IdentityService(admin_pool, settings, JsonLogger("test", io.StringIO()))


def _context(
    tenant: dict[str, Any],
    *,
    level: str | None,
    ownership: bool = False,
    resource_ref: str | None = None,
    conversation_id: str | None = None,
    customer_ref: str | None = None,
) -> IdentityContext:
    return IdentityContext(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        customer_ref=customer_ref,
        identity_level=level,
        ownership_required=ownership,
        conversation_id=conversation_id,
        resource_ref=resource_ref,
    )


async def _widget(
    service: IdentityService, tenant: dict[str, Any], contact_id: str
) -> None:
    await service.record_verified_identity(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        contact_id=contact_id,
        source="widget_hmac",
        identity=VerifiedIdentity(
            customer_id="customer-1",
            level="T1",
            resources=(),
            jti=None,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        ),
    )


async def _enterprise(
    service: IdentityService,
    tenant: dict[str, Any],
    contact_id: str,
    *,
    jti: str = "jti-1",
    resources: tuple[str, ...] = ("order-1",),
) -> None:
    await service.record_verified_identity(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        contact_id=contact_id,
        source="enterprise_sso",
        identity=VerifiedIdentity(
            customer_id="customer-1",
            level="T2",
            resources=resources,
            jti=jti,
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
            issuer="https://issuer.example",
            audience="ai-support-runtime",
            scope="orders:read",
        ),
    )


async def test_identity_levels_are_resolved_per_call(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, _, contact_id, conversation_id = await _setup(admin_pool)
    service = _service(admin_pool, settings)
    await _widget(service, tenant, contact_id)

    assert (await service.check_identity(_context(tenant, level=None))).allowed
    assert (
        await service.check_identity(
            _context(tenant, level="T1", conversation_id=conversation_id)
        )
    ).allowed
    denied = await service.check_identity(
        _context(tenant, level="T2", conversation_id=conversation_id)
    )
    assert denied.allowed is False and denied.code == "IDENTITY_INSUFFICIENT"

    await _enterprise(service, tenant, contact_id)
    assert (
        await service.check_identity(
            _context(tenant, level="T2", conversation_id=conversation_id)
        )
    ).allowed
    t3 = await service.check_identity(
        _context(tenant, level="T3", conversation_id=conversation_id)
    )
    assert t3.allowed is False and t3.code == "IDENTITY_INSUFFICIENT"


async def test_identity_resolves_by_conversation(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, _, contact_id, conversation_id = await _setup(admin_pool)
    service = _service(admin_pool, settings)
    await _enterprise(service, tenant, contact_id)

    decision = await service.check_identity(
        _context(tenant, level="T2", conversation_id=conversation_id)
    )

    assert decision.allowed


async def test_expired_link_does_not_count(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, _, contact_id, _ = await _setup(admin_pool)
    service = _service(admin_pool, settings)
    await _enterprise(service, tenant, contact_id)
    await execute(
        admin_pool,
        "UPDATE identity.contact_identity_links SET expires_at = now() - interval '1 minute'",
    )

    decision = await service.check_identity(_context(tenant, level="T2"))

    assert decision.allowed is False
    assert decision.code == "IDENTITY_INSUFFICIENT"


async def test_ownership_uses_resource_claims(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, _, contact_id, conversation_id = await _setup(admin_pool)
    service = _service(admin_pool, settings)
    await _widget(service, tenant, contact_id)

    widget_only = await service.check_ownership(
        _context(
            tenant,
            level="T2",
            ownership=True,
            resource_ref="order-1",
            conversation_id=conversation_id,
        )
    )
    assert widget_only.allowed is False
    assert widget_only.code == "RESOURCE_NOT_OWNED"

    await _enterprise(service, tenant, contact_id)
    owned = await service.check_ownership(
        _context(
            tenant,
            level="T2",
            ownership=True,
            resource_ref="order-1",
            conversation_id=conversation_id,
        )
    )
    foreign = await service.check_ownership(
        _context(
            tenant,
            level="T2",
            ownership=True,
            resource_ref="order-9",
            conversation_id=conversation_id,
        )
    )
    missing = await service.check_ownership(
        _context(
            tenant,
            level="T2",
            ownership=True,
            resource_ref=None,
            conversation_id=conversation_id,
        )
    )

    assert owned.allowed
    assert foreign.code == "RESOURCE_NOT_OWNED"
    assert missing.code == "RESOURCE_NOT_OWNED"


async def test_duplicate_jti_is_rejected(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, _, contact_id, _ = await _setup(admin_pool)
    service = _service(admin_pool, settings)
    await _enterprise(service, tenant, contact_id, jti="jti-reuse")

    with pytest.raises(IdentityError) as error:
        await _enterprise(service, tenant, contact_id, jti="jti-reuse")

    assert error.value.code == "IDENTITY_CREDENTIAL_INVALID"


async def test_customer_ref_resolves_without_conversation(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, _, contact_id, _ = await _setup(admin_pool)
    service = _service(admin_pool, settings)
    await _enterprise(service, tenant, contact_id)

    decision = await service.check_identity(
        _context(tenant, level="T2", customer_ref="customer-1")
    )

    assert decision.allowed
