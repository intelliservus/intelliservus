from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from jwt.exceptions import InvalidTokenError

from ...common.logging import JsonLogger
from ..outbound.gateway import OutboundBlocked, OutboundGateway, OutboundRequest
from .errors import IdentityError
from .repositories import TrustConfigRecord

SUPPORTED_ALGORITHMS = frozenset({"ES256"})
CLOCK_SKEW_SECONDS = 60
REQUIRED_CLAIMS = (
    "iss",
    "sub",
    "aud",
    "iat",
    "exp",
    "jti",
    "tenant_id",
    "workspace_id",
)


@dataclass(frozen=True)
class VerifiedClaims:
    customer_id: str
    tenant_id: str
    workspace_id: str
    issuer: str
    audience: str
    scope: str
    level: str
    resources: tuple[str, ...]
    issued_at: datetime
    expires_at: datetime
    jti: str
    event: str | None


class _CacheEntry:
    def __init__(self) -> None:
        self.keys: dict[str, Any] = {}
        self.fetched_at = 0.0
        self.last_attempt = 0.0


class JwksCache:
    """JWKS 公钥缓存：只经出站端口拉取，未知 kid 触发一次限频刷新。"""

    def __init__(
        self,
        outbound: OutboundGateway,
        logger: JsonLogger,
        *,
        ttl_seconds: int = 300,
        min_refresh_seconds: int = 30,
        max_bytes: int = 65_536,
    ) -> None:
        self._outbound = outbound
        self._logger = logger
        self._ttl = ttl_seconds
        self._min_refresh = min_refresh_seconds
        self._max_bytes = max_bytes
        self._cache: dict[tuple[str, str], _CacheEntry] = {}

    async def key_for(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        issuer: str,
        jwks_url: str,
        kid: str,
    ) -> Any:
        cache_key = (workspace_id, issuer)
        entry = self._cache.setdefault(cache_key, _CacheEntry())
        now = time.monotonic()
        stale = now - entry.fetched_at >= self._ttl
        missing = kid not in entry.keys
        if stale or missing:
            if not stale and now - entry.last_attempt < self._min_refresh:
                raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
            await self._refresh(entry, tenant_id, workspace_id, jwks_url)
        key = entry.keys.get(kid)
        if key is None:
            raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
        return key

    async def _refresh(
        self,
        entry: _CacheEntry,
        tenant_id: str,
        workspace_id: str,
        jwks_url: str,
    ) -> None:
        entry.last_attempt = time.monotonic()
        try:
            response = await self._outbound.send(
                OutboundRequest(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    method="GET",
                    url=jwks_url,
                    timeout_ms=5000,
                    max_bytes=self._max_bytes,
                    module="identity",
                    profile="tenant",
                )
            )
        except OutboundBlocked as exc:
            self._logger.warn("JWKS_FETCH_BLOCKED", exc.code, issuer=jwks_url)
            raise IdentityError("IDENTITY_CREDENTIAL_INVALID") from exc
        if response.status_code != 200:
            raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
        keys = _parse_jwks(response.body)
        if not keys:
            raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
        entry.keys = keys
        entry.fetched_at = time.monotonic()


def _parse_jwks(body: bytes) -> dict[str, Any]:
    try:
        document = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return {}
    raw_keys = document.get("keys") if isinstance(document, dict) else None
    if not isinstance(raw_keys, list):
        return {}
    keys: dict[str, Any] = {}
    for item in raw_keys:
        if not isinstance(item, dict):
            continue
        kid = item.get("kid")
        if not isinstance(kid, str) or not kid:
            continue
        if item.get("kty") != "EC" or item.get("crv") != "P-256":
            continue
        if item.get("alg") not in (None, "ES256"):
            continue
        try:
            keys[kid] = jwt.PyJWK(item, algorithm="ES256").key
        except jwt.PyJWTError:
            continue
    return keys


async def verify_credential(
    token: str,
    *,
    configs: list[TrustConfigRecord],
    jwks: JwksCache,
    tenant_id: str,
    workspace_id: str,
    audience: str,
    required_event: str | None = None,
    require_level: bool = True,
    now: datetime | None = None,
) -> VerifiedClaims:
    try:
        header = jwt.get_unverified_header(token)
        unverified = jwt.decode(
            token,
            options={
                "verify_signature": False,
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
                "verify_aud": False,
            },
        )
    except InvalidTokenError as exc:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID") from exc
    if header.get("alg") not in SUPPORTED_ALGORITHMS:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
    issuer = unverified.get("iss")
    config = next((item for item in configs if item.issuer == issuer), None)
    if config is None:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
    if not set(config.algorithms) <= SUPPORTED_ALGORITHMS:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")

    key = await jwks.key_for(
        tenant_id=tenant_id,
        workspace_id=workspace_id,
        issuer=config.issuer,
        jwks_url=config.jwks_url,
        kid=kid,
    )
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=["ES256"],
            options={
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
                "verify_aud": False,
                "verify_iss": False,
                "require": list(REQUIRED_CLAIMS),
            },
        )
    except InvalidTokenError as exc:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID") from exc

    current = now or datetime.now(UTC)
    try:
        issued_at = datetime.fromtimestamp(int(claims["iat"]), tz=UTC)
        expires_at = datetime.fromtimestamp(int(claims["exp"]), tz=UTC)
    except (TypeError, ValueError, OSError) as exc:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID") from exc
    skew = timedelta(seconds=CLOCK_SKEW_SECONDS)
    if expires_at < current - skew or issued_at > current + skew:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
    if expires_at - issued_at > timedelta(minutes=15):
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
    if claims.get("iss") != config.issuer:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
    audiences = claims.get("aud")
    if isinstance(audiences, list):
        audience_ok = audience in audiences
    else:
        audience_ok = audiences == audience
    if not audience_ok:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
    if (
        str(claims.get("tenant_id")) != tenant_id
        or str(claims.get("workspace_id")) != workspace_id
    ):
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")

    event = claims.get("event")
    if required_event is not None and event != required_event:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")

    level = "T0"
    if require_level:
        auth_level = claims.get("auth_level")
        if auth_level not in ("t1", "t2"):
            raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
        level = auth_level.upper()
    resources = claims.get("resources") or []
    if not isinstance(resources, list) or not all(
        isinstance(item, str) for item in resources
    ):
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
    scope = claims.get("scope") or ""
    if not isinstance(scope, str):
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")
    customer_id = str(claims.get("sub") or "")
    if not customer_id:
        raise IdentityError("IDENTITY_CREDENTIAL_INVALID")

    return VerifiedClaims(
        customer_id=customer_id,
        tenant_id=tenant_id,
        workspace_id=workspace_id,
        issuer=config.issuer,
        audience=audience,
        scope=scope,
        level=level,
        resources=tuple(resources),
        issued_at=issued_at,
        expires_at=expires_at,
        jti=str(claims.get("jti")),
        event=None if event is None else str(event),
    )
