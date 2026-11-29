from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import uuid4

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..support_adapter.repositories import ConversationsRepository
from .errors import IdentityError
from .repositories import (
    CustomerIdentitiesRepository,
    LinksRepository,
    T3GrantsRepository,
)


class T3Notifier(Protocol):
    async def send(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        conversation_id: str,
        challenge_id: str,
        code: str,
    ) -> None: ...


class LoggingNotifier:
    """默认通知器：只记录 challenge 标识，绝不记录验证码。"""

    def __init__(self, logger: JsonLogger) -> None:
        self._logger = logger

    async def send(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        conversation_id: str,
        challenge_id: str,
        code: str,
    ) -> None:
        self._logger.info(
            "T3_CHALLENGE_CREATED",
            "t3 challenge created",
            None,
            challenge_id=challenge_id,
            conversation_id=conversation_id,
        )


@dataclass(frozen=True)
class Challenge:
    id: str
    expires_at: datetime


class T3Service:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        notifier: T3Notifier | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._notifier = notifier or LoggingNotifier(logger)

    async def create_challenge(
        self, tenant_id: str, workspace_id: str, conversation_id: str
    ) -> dict[str, Any]:
        async with tenant_context(self._pool, tenant_id) as conn:
            contact_id = await ConversationsRepository(conn).find_contact_id(
                conversation_id
            )
            if contact_id is None:
                raise IdentityError("IDENTITY_INSUFFICIENT")
            identities = await LinksRepository(conn).active_for_contact(contact_id)
            t2 = next((item for item in identities if item.trust_level == "T2"), None)
            if t2 is None:
                raise IdentityError("IDENTITY_INSUFFICIENT")
            identity = await CustomerIdentitiesRepository(conn).find_by_customer(
                tenant_id, workspace_id, t2.customer_id
            )
            if identity is None:
                raise IdentityError("IDENTITY_INSUFFICIENT")
            code = f"{secrets.randbelow(1_000_000):06d}"
            salt = secrets.token_hex(16)
            challenge_id = str(uuid4())
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    INSERT INTO identity.t3_challenges
                      (id, tenant_id, workspace_id, conversation_id, contact_id,
                       customer_identity_id, code_hash, salt, max_attempts, expires_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
                            now() + (%s || ' seconds')::interval)
                    RETURNING id, expires_at
                    """,
                    [
                        challenge_id,
                        tenant_id,
                        workspace_id,
                        conversation_id,
                        contact_id,
                        identity.id,
                        _hash_code(code, salt),
                        salt,
                        self._settings.t3_max_attempts,
                        str(self._settings.t3_code_ttl_seconds),
                    ],
                )
                row = await cur.fetchone()
        if row is None:
            raise RuntimeError("t3 challenge insert returned no row")
        await self._notifier.send(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            challenge_id=challenge_id,
            code=code,
        )
        return {"challengeId": challenge_id, "expiresAt": row["expires_at"].isoformat()}

    async def verify(
        self, tenant_id: str, workspace_id: str, conversation_id: str, code: str
    ) -> dict[str, Any]:
        async with tenant_context(self._pool, tenant_id) as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT id, contact_id, customer_identity_id, code_hash, salt,
                           attempts, max_attempts, expires_at, consumed_at
                      FROM identity.t3_challenges
                     WHERE tenant_id = %s AND workspace_id = %s
                       AND conversation_id = %s
                     ORDER BY created_at DESC LIMIT 1
                    """,
                    [tenant_id, workspace_id, conversation_id],
                )
                row = await cur.fetchone()
            if row is None or row["consumed_at"] is not None or row["expires_at"] <= _now():
                raise IdentityError("IDENTITY_INSUFFICIENT")
            if int(row["attempts"]) >= int(row["max_attempts"]):
                raise IdentityError("IDENTITY_INSUFFICIENT")
            if not secrets.compare_digest(
                str(row["code_hash"]), _hash_code(code, str(row["salt"]))
            ):
                challenge_id = str(row["id"])
            else:
                challenge_id = None
            expires_at = None
            if challenge_id is None:
                await conn.execute(
                    "UPDATE identity.t3_challenges SET consumed_at = now() WHERE id = %s",
                    [row["id"]],
                )
                expires_at = await T3GrantsRepository(conn).create(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    contact_id=str(row["contact_id"]),
                    customer_identity_id=str(row["customer_identity_id"]),
                    ttl_seconds=self._settings.t3_grant_ttl_seconds,
                )
        if challenge_id is not None:
            async with tenant_context(self._pool, tenant_id) as conn:
                await conn.execute(
                    "UPDATE identity.t3_challenges SET attempts = attempts + 1, "
                    "consumed_at = CASE WHEN attempts + 1 >= max_attempts "
                    "THEN now() ELSE consumed_at END WHERE id = %s",
                    [challenge_id],
                )
            raise IdentityError("IDENTITY_INSUFFICIENT")
        assert expires_at is not None
        return {"grantExpiresAt": expires_at.isoformat()}


def _hash_code(code: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}{code}".encode()).hexdigest()


def _now() -> datetime:
    from datetime import UTC

    return datetime.now(UTC)
