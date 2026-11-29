from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ...database.repository import Repository

LEVEL_ORDER = {"T0": 0, "T1": 1, "T2": 2, "T3": 3}


@dataclass(frozen=True)
class CustomerIdentityRecord:
    id: str
    tenant_id: str
    workspace_id: str
    customer_id: str
    trust_level: str
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "customerId": self.customer_id,
            "trustLevel": self.trust_level,
            "status": self.status,
        }


@dataclass(frozen=True)
class LinkRecord:
    id: str
    tenant_id: str
    workspace_id: str
    contact_id: str
    customer_identity_id: str
    source: str
    credential_jti: str | None
    verified_at: datetime
    expires_at: datetime
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "contactId": self.contact_id,
            "customerIdentityId": self.customer_identity_id,
            "source": self.source,
            "verifiedAt": self.verified_at.isoformat(),
            "expiresAt": self.expires_at.isoformat(),
            "status": self.status,
        }


@dataclass(frozen=True)
class ActiveIdentity:
    link_id: str
    customer_id: str
    trust_level: str
    source: str
    credential_jti: str | None
    resources: tuple[str, ...]
    expires_at: datetime


@dataclass(frozen=True)
class TrustConfigRecord:
    id: str
    tenant_id: str
    workspace_id: str
    issuer: str
    jwks_url: str
    algorithms: tuple[str, ...]
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workspaceId": self.workspace_id,
            "issuer": self.issuer,
            "jwksUrl": self.jwks_url,
            "algorithms": list(self.algorithms),
            "status": self.status,
        }


class CustomerIdentitiesRepository(Repository):
    async def get_or_create(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        customer_id: str,
        trust_level: str,
    ) -> CustomerIdentityRecord:
        identity_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO identity.customer_identities
                  (id, tenant_id, workspace_id, customer_id, trust_level)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, workspace_id, customer_id) DO UPDATE
                   SET trust_level = CASE
                         WHEN EXCLUDED.trust_level > customer_identities.trust_level
                         THEN EXCLUDED.trust_level
                         ELSE customer_identities.trust_level
                       END,
                       updated_at = now()
                RETURNING id, tenant_id, workspace_id, customer_id, trust_level, status
                """,
                [identity_id, tenant_id, workspace_id, customer_id, trust_level],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("customer identity upsert returned no row")
        return _identity(row)

    async def find_by_customer(
        self, tenant_id: str, workspace_id: str, customer_id: str
    ) -> CustomerIdentityRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, customer_id, trust_level, status
                  FROM identity.customer_identities
                 WHERE tenant_id = %s AND workspace_id = %s AND customer_id = %s
                """,
                [tenant_id, workspace_id, customer_id],
            )
            row = await cur.fetchone()
        return None if row is None else _identity(row)


class IdentityCredentialsRepository(Repository):
    async def insert(
        self,
        *,
        jti: str,
        tenant_id: str,
        workspace_id: str,
        customer_id: str,
        issuer: str,
        audience: str,
        scope: str,
        auth_level: str,
        resources: list[str],
        issued_at: datetime,
        expires_at: datetime,
    ) -> bool:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO identity.identity_credentials
                  (jti, tenant_id, workspace_id, customer_id, issuer, audience,
                   scope, auth_level, resources, issued_at, expires_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (jti) DO NOTHING
                """,
                [
                    jti,
                    tenant_id,
                    workspace_id,
                    customer_id,
                    issuer,
                    audience,
                    scope,
                    auth_level,
                    Jsonb(resources),
                    issued_at,
                    expires_at,
                ],
            )
            return cur.rowcount == 1

    async def revoke_for_customer(
        self, tenant_id: str, workspace_id: str, customer_id: str
    ) -> None:
        await self.conn.execute(
            """
            UPDATE identity.identity_credentials
               SET revoked_at = COALESCE(revoked_at, now())
             WHERE tenant_id = %s AND workspace_id = %s AND customer_id = %s
            """,
            [tenant_id, workspace_id, customer_id],
        )


class LinksRepository(Repository):
    async def upsert(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        contact_id: str,
        customer_identity_id: str,
        source: str,
        credential_jti: str | None,
        verified_at: datetime,
        expires_at: datetime,
    ) -> LinkRecord:
        link_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO identity.contact_identity_links
                  (id, tenant_id, workspace_id, contact_id, customer_identity_id,
                   source, credential_jti, verified_at, expires_at, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'active')
                ON CONFLICT (contact_id, customer_identity_id) DO UPDATE
                   SET source = EXCLUDED.source,
                       credential_jti = EXCLUDED.credential_jti,
                       verified_at = EXCLUDED.verified_at,
                       expires_at = EXCLUDED.expires_at,
                       status = 'active'
                RETURNING id, tenant_id, workspace_id, contact_id, customer_identity_id,
                          source, credential_jti, verified_at, expires_at, status
                """,
                [
                    link_id,
                    tenant_id,
                    workspace_id,
                    contact_id,
                    customer_identity_id,
                    source,
                    credential_jti,
                    verified_at,
                    expires_at,
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("identity link upsert returned no row")
        return _link(row)

    async def active_for_contact(self, contact_id: str) -> list[ActiveIdentity]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT l.id AS link_id, ci.customer_id, ci.trust_level, l.source,
                       l.credential_jti, l.expires_at,
                       COALESCE(c.resources, '[]'::jsonb) AS resources
                  FROM identity.contact_identity_links l
                  JOIN identity.customer_identities ci
                    ON ci.id = l.customer_identity_id
                  LEFT JOIN identity.identity_credentials c
                    ON c.jti = l.credential_jti
                 WHERE l.contact_id = %s
                   AND l.status = 'active'
                   AND l.expires_at > now()
                   AND ci.status = 'active'
                """,
                [contact_id],
            )
            rows = await cur.fetchall()
        identities = [
            ActiveIdentity(
                link_id=str(row["link_id"]),
                customer_id=str(row["customer_id"]),
                trust_level=str(row["trust_level"]),
                source=str(row["source"]),
                credential_jti=(
                    None if row["credential_jti"] is None else str(row["credential_jti"])
                ),
                resources=tuple(str(item) for item in row["resources"] or []),
                expires_at=row["expires_at"],
            )
            for row in rows
        ]
        return sorted(
            identities,
            key=lambda identity: LEVEL_ORDER.get(identity.trust_level, 0),
            reverse=True,
        )

    async def active_for_customer(
        self, tenant_id: str, workspace_id: str, customer_id: str
    ) -> list[ActiveIdentity]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT l.id AS link_id, ci.customer_id, ci.trust_level, l.source,
                       l.credential_jti, l.expires_at,
                       COALESCE(c.resources, '[]'::jsonb) AS resources
                  FROM identity.contact_identity_links l
                  JOIN identity.customer_identities ci
                    ON ci.id = l.customer_identity_id
                  LEFT JOIN identity.identity_credentials c
                    ON c.jti = l.credential_jti
                 WHERE ci.tenant_id = %s AND ci.workspace_id = %s
                   AND ci.customer_id = %s
                   AND l.status = 'active'
                   AND l.expires_at > now()
                   AND ci.status = 'active'
                """,
                [tenant_id, workspace_id, customer_id],
            )
            rows = await cur.fetchall()
        identities = [
            ActiveIdentity(
                link_id=str(row["link_id"]),
                customer_id=str(row["customer_id"]),
                trust_level=str(row["trust_level"]),
                source=str(row["source"]),
                credential_jti=(
                    None if row["credential_jti"] is None else str(row["credential_jti"])
                ),
                resources=tuple(str(item) for item in row["resources"] or []),
                expires_at=row["expires_at"],
            )
            for row in rows
        ]
        return sorted(
            identities,
            key=lambda identity: LEVEL_ORDER.get(identity.trust_level, 0),
            reverse=True,
        )

    async def list_for_workspace(self, workspace_id: str) -> list[LinkRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, contact_id, customer_identity_id,
                       source, credential_jti, verified_at, expires_at, status
                  FROM identity.contact_identity_links
                 WHERE workspace_id = %s
                 ORDER BY verified_at DESC
                 LIMIT 200
                """,
                [workspace_id],
            )
            rows = await cur.fetchall()
        return [_link(row) for row in rows]

    async def find_by_id(self, link_id: str) -> LinkRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, contact_id, customer_identity_id,
                       source, credential_jti, verified_at, expires_at, status
                  FROM identity.contact_identity_links WHERE id = %s
                """,
                [link_id],
            )
            row = await cur.fetchone()
        return None if row is None else _link(row)

    async def revoke(self, link_id: str, *, status: str = "revoked") -> None:
        await self.conn.execute(
            "UPDATE identity.contact_identity_links SET status = %s WHERE id = %s",
            [status, link_id],
        )

    async def revoke_for_customer(
        self, tenant_id: str, workspace_id: str, customer_id: str
    ) -> None:
        await self.conn.execute(
            """
            UPDATE identity.contact_identity_links l
               SET status = 'revoked'
              FROM identity.customer_identities ci
             WHERE l.customer_identity_id = ci.id
               AND ci.tenant_id = %s AND ci.workspace_id = %s AND ci.customer_id = %s
               AND l.status = 'active'
            """,
            [tenant_id, workspace_id, customer_id],
        )


class VerificationsRepository(Repository):
    async def consume(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        kind: str,
        nonce: str,
        subject: str | None,
    ) -> bool:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO identity.verifications
                  (id, tenant_id, workspace_id, kind, nonce, subject)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, kind, nonce) DO NOTHING
                """,
                [str(uuid4()), tenant_id, workspace_id, kind, nonce, subject],
            )
            return cur.rowcount == 1


class TrustConfigsRepository(Repository):
    async def list_active(self, workspace_id: str) -> list[TrustConfigRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, issuer, jwks_url, algorithms, status
                  FROM identity.trust_configs
                 WHERE workspace_id = %s AND status = 'active'
                 ORDER BY issuer
                """,
                [workspace_id],
            )
            rows = await cur.fetchall()
        return [_config(row) for row in rows]

    async def find(self, workspace_id: str, issuer: str) -> TrustConfigRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, issuer, jwks_url, algorithms, status
                  FROM identity.trust_configs
                 WHERE workspace_id = %s AND issuer = %s
                """,
                [workspace_id, issuer],
            )
            row = await cur.fetchone()
        return None if row is None else _config(row)

    async def upsert(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        issuer: str,
        jwks_url: str,
        algorithms: list[str],
    ) -> TrustConfigRecord:
        config_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO identity.trust_configs
                  (id, tenant_id, workspace_id, issuer, jwks_url, algorithms)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (workspace_id, issuer) DO UPDATE
                   SET jwks_url = EXCLUDED.jwks_url,
                       algorithms = EXCLUDED.algorithms,
                       status = 'active',
                       updated_at = now()
                RETURNING id, tenant_id, workspace_id, issuer, jwks_url, algorithms, status
                """,
                [
                    config_id,
                    tenant_id,
                    workspace_id,
                    issuer,
                    jwks_url,
                    algorithms,
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("trust config upsert returned no row")
        return _config(row)

    async def disable(self, workspace_id: str, issuer: str) -> None:
        await self.conn.execute(
            """
            UPDATE identity.trust_configs
               SET status = 'disabled', updated_at = now()
             WHERE workspace_id = %s AND issuer = %s
            """,
            [workspace_id, issuer],
        )


def _identity(row: dict[str, Any]) -> CustomerIdentityRecord:
    return CustomerIdentityRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        customer_id=str(row["customer_id"]),
        trust_level=str(row["trust_level"]),
        status=str(row["status"]),
    )


def _link(row: dict[str, Any]) -> LinkRecord:
    return LinkRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        contact_id=str(row["contact_id"]),
        customer_identity_id=str(row["customer_identity_id"]),
        source=str(row["source"]),
        credential_jti=None if row["credential_jti"] is None else str(row["credential_jti"]),
        verified_at=row["verified_at"],
        expires_at=row["expires_at"],
        status=str(row["status"]),
    )


def _config(row: dict[str, Any]) -> TrustConfigRecord:
    return TrustConfigRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        issuer=str(row["issuer"]),
        jwks_url=str(row["jwks_url"]),
        algorithms=tuple(row["algorithms"] or ()),
        status=str(row["status"]),
    )


class T3GrantsRepository(Repository):
    async def create(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        contact_id: str,
        customer_identity_id: str,
        ttl_seconds: int,
    ) -> datetime:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO identity.t3_grants
                  (id, tenant_id, workspace_id, contact_id, customer_identity_id, expires_at)
                VALUES (%s, %s, %s, %s, %s,
                        now() + (%s || ' seconds')::interval)
                RETURNING expires_at
                """,
                [
                    str(uuid4()),
                    tenant_id,
                    workspace_id,
                    contact_id,
                    customer_identity_id,
                    str(ttl_seconds),
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("t3 grant insert returned no row")
        expires_at = row[0]
        if not isinstance(expires_at, datetime):
            raise RuntimeError("t3 grant returned invalid expiry")
        return expires_at

    async def active_for_contact(
        self, tenant_id: str, workspace_id: str, contact_id: str
    ) -> datetime | None:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                SELECT expires_at FROM identity.t3_grants
                 WHERE tenant_id = %s AND workspace_id = %s AND contact_id = %s
                   AND expires_at > now()
                 ORDER BY expires_at DESC LIMIT 1
                """,
                [tenant_id, workspace_id, contact_id],
            )
            row = await cur.fetchone()
        return None if row is None else row[0]
