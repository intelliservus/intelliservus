from __future__ import annotations

import io
import json
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from psycopg_pool import AsyncConnectionPool

from saas_api.common.config import Settings
from saas_api.common.errors import AppError
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.identity.dto import EnterpriseRevokeRequest, EnterpriseVerifyRequest
from saas_api.modules.identity.enterprise import EnterpriseVerifier
from saas_api.modules.identity.service import IdentityService
from saas_api.modules.support_adapter.repositories import (
    ContactsRepository,
    ConversationsRepository,
)
from saas_api.modules.tooling.identity import IdentityContext
from saas_api.modules.tooling.outbound import (
    OutboundRequest,
    OutboundResponse,
)
from support import create_tenant, execute, fetch_all, insert_returning

pytestmark = pytest.mark.usefixtures("clean_db")

ISSUER = "https://issuer.example"
AUDIENCE = "ai-support-runtime"


class FakeOutbound:
    def __init__(self, keys: list[dict[str, Any]]) -> None:
        self.keys = keys

    async def send(self, request: OutboundRequest) -> OutboundResponse:
        return OutboundResponse(
            status_code=200,
            headers={},
            body=json.dumps({"keys": self.keys}).encode(),
            final_url=request.url,
            resolved_ips=("93.184.216.34",),
            redirect_chain=(request.url,),
        )

    async def validate_target(self, url: str) -> tuple[str, ...]:
        return ("93.184.216.34",)


def _key_pair(kid: str = "key-1") -> tuple[Any, dict[str, Any]]:
    algorithm = jwt.algorithms.get_default_algorithms()["ES256"]
    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk = json.loads(algorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = kid
    jwk["alg"] = "ES256"
    return private_key, jwk


def _token(
    key: Any,
    tenant: dict[str, Any],
    *,
    jti: str = "jti-1",
    event: str | None = None,
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "iss": ISSUER,
        "sub": "customer-1",
        "aud": AUDIENCE,
        "tenant_id": tenant["tenant_id"],
        "workspace_id": tenant["workspace_ids"][0],
        "scope": "orders:read",
        "auth_level": "t2",
        "resources": ["order-1"],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
        "jti": jti,
    }
    if event is not None:
        payload["event"] = event
        payload.pop("auth_level")
    return jwt.encode(payload, key, algorithm="ES256", headers={"kid": "key-1"})


async def _setup(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> tuple[dict[str, Any], str, str, IdentityService, Any]:
    tenant = await create_tenant(admin_pool, "Enterprise Tenant", suffixes=("a",))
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
    await execute(
        admin_pool,
        """
        INSERT INTO identity.trust_configs (tenant_id, workspace_id, issuer, jwks_url)
        VALUES (%s, %s, %s, %s)
        """,
        [tenant_id, workspace_id, ISSUER, f"{ISSUER}/jwks.json"],
    )
    private_key, jwk = _key_pair()
    verifier = EnterpriseVerifier(
        admin_pool, settings, JsonLogger("test", io.StringIO()), outbound=FakeOutbound([jwk])
    )
    service = IdentityService(
        admin_pool,
        settings,
        JsonLogger("test", io.StringIO()),
        enterprise_verifier=verifier,
    )
    return tenant, conversation_id, contact_id, service, private_key


def _context(
    tenant: dict[str, Any], *, level: str, conversation_id: str | None = None
) -> IdentityContext:
    return IdentityContext(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        customer_ref=None,
        identity_level=level,
        ownership_required=False,
        conversation_id=conversation_id,
    )


async def test_enterprise_verify_creates_t2_link(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _, service, private_key = await _setup(admin_pool, settings)

    result = await service.enterprise_verify(
        EnterpriseVerifyRequest(
            workspace_id=tenant["workspace_ids"][0],
            conversation_id=conversation_id,
            credential=_token(private_key, tenant),
        )
    )

    assert result["trustLevel"] == "T2"
    links = await fetch_all(
        admin_pool, "SELECT source, status FROM identity.contact_identity_links"
    )
    assert links == [{"source": "enterprise_sso", "status": "active"}]
    credentials = await fetch_all(
        admin_pool, "SELECT auth_level, resources FROM identity.identity_credentials"
    )
    assert credentials == [{"auth_level": "t2", "resources": ["order-1"]}]
    assert (
        await service.check_identity(
            _context(tenant, level="T2", conversation_id=conversation_id)
        )
    ).allowed


async def test_enterprise_verify_rejects_replayed_jti(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _, service, private_key = await _setup(admin_pool, settings)
    body = EnterpriseVerifyRequest(
        workspace_id=tenant["workspace_ids"][0],
        conversation_id=conversation_id,
        credential=_token(private_key, tenant, jti="jti-reuse"),
    )

    await service.enterprise_verify(body)
    with pytest.raises(AppError) as error:
        await service.enterprise_verify(body)

    assert error.value.status == 403
    assert error.value.code == "IDENTITY_CREDENTIAL_INVALID"


async def test_enterprise_verify_rejects_invalid_signature(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _, service, private_key = await _setup(admin_pool, settings)
    other_key, _ = _key_pair("key-1")

    with pytest.raises(AppError) as error:
        await service.enterprise_verify(
            EnterpriseVerifyRequest(
                workspace_id=tenant["workspace_ids"][0],
                conversation_id=conversation_id,
                credential=_token(other_key, tenant),
            )
        )

    assert error.value.code == "IDENTITY_CREDENTIAL_INVALID"


async def test_enterprise_revocation_invalidates_all_links(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _, service, private_key = await _setup(admin_pool, settings)
    await service.enterprise_verify(
        EnterpriseVerifyRequest(
            workspace_id=tenant["workspace_ids"][0],
            conversation_id=conversation_id,
            credential=_token(private_key, tenant),
        )
    )

    result = await service.enterprise_revoke(
        EnterpriseRevokeRequest(
            workspace_id=tenant["workspace_ids"][0],
            credential=_token(private_key, tenant, jti="jti-revoke", event="revoke"),
        )
    )
    links = await fetch_all(admin_pool, "SELECT status FROM identity.contact_identity_links")
    credentials = await fetch_all(
        admin_pool, "SELECT revoked_at FROM identity.identity_credentials"
    )

    assert result == {"revoked": True}
    assert links == [{"status": "revoked"}]
    assert credentials[0]["revoked_at"] is not None
    decision = await service.check_identity(
        _context(tenant, level="T2", conversation_id=conversation_id)
    )
    assert decision.allowed is False
    assert decision.code == "IDENTITY_INSUFFICIENT"
