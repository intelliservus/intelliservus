from __future__ import annotations

import io
import json
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from saas_api.common.logging import JsonLogger
from saas_api.modules.identity.errors import IdentityError
from saas_api.modules.identity.jws import JwksCache, verify_credential
from saas_api.modules.identity.repositories import TrustConfigRecord
from saas_api.modules.tooling.outbound import (
    OutboundBlocked,
    OutboundRequest,
    OutboundResponse,
)

TENANT = "11111111-1111-1111-1111-111111111111"
WORKSPACE = "22222222-2222-2222-2222-222222222222"
ISSUER = "https://issuer.example"
AUDIENCE = "ai-support-runtime"


class FakeOutbound:
    def __init__(self, keys: list[dict[str, Any]], *, error: Exception | None = None) -> None:
        self.keys = keys
        self.error = error
        self.calls = 0

    async def send(self, request: OutboundRequest) -> OutboundResponse:
        self.calls += 1
        if self.error is not None:
            raise self.error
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


def _keys() -> tuple[Any, dict[str, Any], Any, dict[str, Any]]:
    algorithm = jwt.algorithms.get_default_algorithms()["ES256"]
    first = ec.generate_private_key(ec.SECP256R1())
    second = ec.generate_private_key(ec.SECP256R1())
    first_jwk = json.loads(algorithm.to_jwk(first.public_key()))
    first_jwk["kid"] = "key-1"
    first_jwk["alg"] = "ES256"
    second_jwk = json.loads(algorithm.to_jwk(second.public_key()))
    second_jwk["kid"] = "key-2"
    second_jwk["alg"] = "ES256"
    return first, first_jwk, second, second_jwk


def _config() -> TrustConfigRecord:
    return TrustConfigRecord(
        id="config-1",
        tenant_id=TENANT,
        workspace_id=WORKSPACE,
        issuer=ISSUER,
        jwks_url="https://issuer.example/jwks.json",
        algorithms=("ES256",),
        status="active",
    )


def _token(
    key: Any,
    *,
    kid: str = "key-1",
    overrides: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "iss": ISSUER,
        "sub": "customer-1",
        "aud": AUDIENCE,
        "tenant_id": TENANT,
        "workspace_id": WORKSPACE,
        "scope": "orders:read",
        "auth_level": "t2",
        "resources": ["order-1"],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
        "jti": "jti-1",
    }
    payload.update(overrides or {})
    return jwt.encode(payload, key, algorithm="ES256", headers={"kid": kid})


def _verify(token: str, outbound: FakeOutbound) -> Any:
    jwks = JwksCache(outbound, JsonLogger("test", io.StringIO()))
    return verify_credential(
        token,
        configs=[_config()],
        jwks=jwks,
        tenant_id=TENANT,
        workspace_id=WORKSPACE,
        audience=AUDIENCE,
    )


async def test_valid_credential_yields_claims() -> None:
    private_key, jwk, _, _ = _keys()
    outbound = FakeOutbound([jwk])

    claims = await _verify(_token(private_key), outbound)

    assert claims.customer_id == "customer-1"
    assert claims.level == "T2"
    assert claims.resources == ("order-1",)
    assert claims.issuer == ISSUER
    assert outbound.calls == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "other-audience"},
        {"iss": "https://evil.example"},
        {"tenant_id": "33333333-3333-3333-3333-333333333333"},
        {"workspace_id": "44444444-4444-4444-4444-444444444444"},
    ],
)
async def test_bad_claims_are_rejected(overrides: dict[str, Any]) -> None:
    private_key, jwk, _, _ = _keys()

    with pytest.raises(IdentityError) as error:
        await _verify(_token(private_key, overrides=overrides), FakeOutbound([jwk]))

    assert error.value.code == "IDENTITY_CREDENTIAL_INVALID"


async def test_expired_and_overlong_tokens_are_rejected() -> None:
    private_key, jwk, _, _ = _keys()
    now = datetime.now(UTC)
    expired = _token(
        private_key,
        overrides={
            "iat": int((now - timedelta(minutes=30)).timestamp()),
            "exp": int((now - timedelta(minutes=10)).timestamp()),
        },
    )
    overlong = _token(
        private_key,
        overrides={
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=2)).timestamp()),
        },
    )

    for token in (expired, overlong):
        with pytest.raises(IdentityError):
            await _verify(token, FakeOutbound([jwk]))


async def test_tampered_signature_is_rejected() -> None:
    private_key, jwk, _, _ = _keys()
    token = _token(private_key)
    tampered = token[:-2] + ("A" if token[-2] != "A" else "B") + token[-1]

    with pytest.raises(IdentityError):
        await _verify(tampered, FakeOutbound([jwk]))


async def test_unsupported_algorithm_is_rejected() -> None:
    private_key, jwk, _, _ = _keys()
    token = jwt.encode(
        {
            "iss": ISSUER,
            "sub": "customer-1",
            "aud": AUDIENCE,
            "tenant_id": TENANT,
            "workspace_id": WORKSPACE,
            "iat": int(datetime.now(UTC).timestamp()),
            "exp": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp()),
            "jti": "jti-1",
            "auth_level": "t2",
        },
        "x" * 32,
        algorithm="HS256",
        headers={"kid": "key-1"},
    )

    with pytest.raises(IdentityError):
        await _verify(token, FakeOutbound([jwk]))


async def test_jwks_is_cached_and_rotates_on_unknown_kid() -> None:
    first, first_jwk, second, second_jwk = _keys()
    outbound = FakeOutbound([first_jwk])
    jwks = JwksCache(
        outbound, JsonLogger("test", io.StringIO()), min_refresh_seconds=0
    )

    async def once(token: str) -> Any:
        return await verify_credential(
            token,
            configs=[_config()],
            jwks=jwks,
            tenant_id=TENANT,
            workspace_id=WORKSPACE,
            audience=AUDIENCE,
        )

    await once(_token(first, kid="key-1"))
    await once(_token(first, kid="key-1"))
    assert outbound.calls == 1

    outbound.keys = [second_jwk]
    claims = await once(_token(second, kid="key-2", overrides={"jti": "jti-2"}))
    assert claims.customer_id == "customer-1"
    assert outbound.calls == 2


async def test_unreachable_jwks_fails_closed() -> None:
    private_key, jwk, _, _ = _keys()
    outbound = FakeOutbound([jwk], error=OutboundBlocked("OUTBOUND_BLOCKED", "blocked"))

    with pytest.raises(IdentityError):
        await _verify(_token(private_key), outbound)


async def test_revocation_requires_event_claim() -> None:
    private_key, jwk, _, _ = _keys()
    outbound = FakeOutbound([jwk])
    jwks = JwksCache(outbound, JsonLogger("test", io.StringIO()))

    claims = await verify_credential(
        _token(private_key, overrides={"event": "revoke", "auth_level": None}),
        configs=[_config()],
        jwks=jwks,
        tenant_id=TENANT,
        workspace_id=WORKSPACE,
        audience=AUDIENCE,
        required_event="revoke",
        require_level=False,
    )
    assert claims.event == "revoke"
    with pytest.raises(IdentityError):
        await verify_credential(
            _token(private_key, overrides={"jti": "jti-2"}),
            configs=[_config()],
            jwks=jwks,
            tenant_id=TENANT,
            workspace_id=WORKSPACE,
            audience=AUDIENCE,
            required_event="revoke",
            require_level=False,
        )
