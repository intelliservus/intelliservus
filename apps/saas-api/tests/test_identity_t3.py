from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from saas_api.common.config import Settings
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.identity.errors import IdentityError
from saas_api.modules.identity.service import IdentityService, VerifiedIdentity
from saas_api.modules.identity.t3 import T3Service
from saas_api.modules.support_adapter.repositories import (
    ContactsRepository,
    ConversationsRepository,
)
from saas_api.modules.tooling.identity import IdentityContext
from support import create_tenant, insert_returning

pytestmark = pytest.mark.usefixtures("clean_db")


class CaptureNotifier:
    def __init__(self) -> None:
        self.codes: list[str] = []

    async def send(self, **kwargs: Any) -> None:
        self.codes.append(str(kwargs["code"]))


async def _setup(
    admin_pool: AsyncConnectionPool, settings: Settings, *, with_t2: bool = True
) -> tuple[dict[str, Any], str, str, IdentityService, CaptureNotifier]:
    tenant = await create_tenant(admin_pool, "T3 Tenant", suffixes=("a",))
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
    service = IdentityService(admin_pool, settings, JsonLogger("test", io.StringIO()))
    if with_t2:
        await service.record_verified_identity(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            contact_id=contact_id,
            source="enterprise_sso",
            identity=VerifiedIdentity(
                customer_id="customer-1",
                level="T2",
                resources=("order-1",),
                jti="jti-t3",
                expires_at=datetime.now(UTC) + timedelta(minutes=15),
                issuer="https://issuer.example",
                audience="ai-support-runtime",
            ),
        )
    notifier = CaptureNotifier()
    return tenant, conversation_id, contact_id, service, notifier


def _context(tenant: dict[str, Any], conversation_id: str) -> IdentityContext:
    return IdentityContext(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        customer_ref=None,
        identity_level="T3",
        ownership_required=False,
        conversation_id=conversation_id,
    )


async def _challenge_hash(admin_pool: AsyncConnectionPool) -> str:
    async with admin_pool.connection() as conn:
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute("SELECT code_hash FROM identity.t3_challenges LIMIT 1")
            row = await cur.fetchone()
    assert row is not None
    return str(row["code_hash"])


async def test_t3_challenge_and_verify_flow(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _, service, notifier = await _setup(admin_pool, settings)
    t3 = T3Service(
        admin_pool, settings, JsonLogger("test", io.StringIO()), notifier=notifier
    )
    before = await service.check_identity(_context(tenant, conversation_id))
    assert before.allowed is False

    challenge = await t3.create_challenge(
        tenant["tenant_id"], tenant["workspace_ids"][0], conversation_id
    )
    assert len(notifier.codes) == 1
    code = notifier.codes[0]
    assert code not in await _challenge_hash(admin_pool)
    wrong = "000000" if code != "000000" else "111111"
    with pytest.raises(IdentityError):
        await t3.verify(
            tenant["tenant_id"], tenant["workspace_ids"][0], conversation_id, wrong
        )
    grant = await t3.verify(
        tenant["tenant_id"], tenant["workspace_ids"][0], conversation_id, code
    )

    after = await service.check_identity(_context(tenant, conversation_id))
    assert grant["grantExpiresAt"]
    assert after.allowed is True
    assert challenge["challengeId"]


async def test_t3_requires_t2_link(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _, _, notifier = await _setup(
        admin_pool, settings, with_t2=False
    )
    t3 = T3Service(
        admin_pool, settings, JsonLogger("test", io.StringIO()), notifier=notifier
    )

    with pytest.raises(IdentityError):
        await t3.create_challenge(
            tenant["tenant_id"], tenant["workspace_ids"][0], conversation_id
        )
    assert notifier.codes == []


async def test_attempt_limit_invalidates_challenge(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, conversation_id, _, _, notifier = await _setup(admin_pool, settings)
    t3 = T3Service(
        admin_pool, settings, JsonLogger("test", io.StringIO()), notifier=notifier
    )
    await t3.create_challenge(
        tenant["tenant_id"], tenant["workspace_ids"][0], conversation_id
    )
    code = notifier.codes[0]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(settings.t3_max_attempts):
        with pytest.raises(IdentityError):
            await t3.verify(
                tenant["tenant_id"], tenant["workspace_ids"][0], conversation_id, wrong
            )

    with pytest.raises(IdentityError):
        await t3.verify(
            tenant["tenant_id"], tenant["workspace_ids"][0], conversation_id, code
        )
