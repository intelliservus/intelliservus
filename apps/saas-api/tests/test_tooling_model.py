from __future__ import annotations

import pytest

from saas_api.modules.tooling.identity import (
    ConservativeIdentityCheck,
    IdentityContext,
)
from saas_api.modules.tooling.model import (
    ALLOW,
    CONFIRMATION_REQUIRED,
    DENY,
    MOCK,
    ToolDefinitionError,
    canonical_json,
    checksum,
    idempotency_key,
    render_url,
    risk_decision,
    validate_url_template,
)
from saas_api.modules.tooling.schema import (
    ToolSchemaError,
    check_schema,
    validate_instance,
)


def test_url_template_allows_path_and_query_placeholders() -> None:
    template = "https://api.example.com/orders/{order_id}?lang={lang}"
    assert validate_url_template(template) == ("order_id", "lang")
    assert (
        render_url(template, {"order_id": "A/1", "lang": "zh"})
        == "https://api.example.com/orders/A%2F1?lang=zh"
    )


@pytest.mark.parametrize(
    "template",
    [
        "ftp://api.example.com/orders",
        "https://{host}/orders",
        "https://api.example.com:8443/orders",
        "https://user:pass@api.example.com/orders",
        "https://api.example.com/orders#frag",
        "https://api.example.com/orders/{bad-name}",
        "https://api.example.com/orders/{open",
    ],
)
def test_url_template_rejects_uncontrolled_targets(template: str) -> None:
    with pytest.raises(ToolDefinitionError):
        validate_url_template(template)


def test_render_url_requires_all_params() -> None:
    with pytest.raises(ToolDefinitionError):
        render_url("https://api.example.com/orders/{id}", {})


def test_checksum_is_stable_and_order_independent() -> None:
    first = checksum({"b": 2, "a": 1})
    second = checksum({"a": 1, "b": 2})
    assert first == second
    assert first.startswith("sha256:")


def test_canonical_json_normalizes_nested_values() -> None:
    assert canonical_json({"z": [1, {"b": 2, "a": 1}], "a": "中文"}) == (
        '{"a":"中文","z":[1,{"a":1,"b":2}]}'
    )


def test_idempotency_key_depends_on_business_ref_and_params() -> None:
    base = {
        "tenant_id": "t",
        "workspace_id": "w",
        "tool_version_id": "v",
        "business_action_ref": "run:1",
        "params": {"order": "A1", "note": "x"},
    }
    assert idempotency_key(**base) == idempotency_key(
        **{**base, "params": {"note": "x", "order": "A1"}}
    )
    assert idempotency_key(**base) != idempotency_key(
        **{**base, "business_action_ref": "run:2"}
    )
    assert idempotency_key(**base) != idempotency_key(
        **{**base, "params": {"order": "A1", "note": "y"}}
    )


@pytest.mark.parametrize(
    ("risk", "autonomy", "expected"),
    [
        ("R0", "A0", ALLOW),
        ("R1", "A2", ALLOW),
        ("R2", "A0", MOCK),
        ("R2", "A1", CONFIRMATION_REQUIRED),
        ("R2", "A2", ALLOW),
        ("R3", "A0", DENY),
        ("R3", "A1", CONFIRMATION_REQUIRED),
        ("R3", "A2", DENY),
        ("R9", "A0", DENY),
    ],
)
def test_risk_matrix(risk: str, autonomy: str, expected: str) -> None:
    assert risk_decision(risk, autonomy) == expected


def test_schema_accepts_local_refs_and_reports_instance_errors() -> None:
    schema = {
        "type": "object",
        "properties": {"order": {"$ref": "#/$defs/order"}},
        "required": ["order"],
        "$defs": {"order": {"type": "string", "minLength": 2}},
    }
    check_schema(schema)
    assert validate_instance(schema, {"order": "A1"}) == []
    errors = validate_instance(schema, {"order": 1})
    assert len(errors) == 1
    assert errors[0].startswith("order:")


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "object", "properties": {"x": {"$ref": "https://example.com/s.json"}}},
        {"type": "object", "$id": "https://example.com/schema.json"},
        {"type": "nonsense"},
        "not-an-object",
    ],
)
def test_schema_rejects_invalid_or_remote_definitions(schema: object) -> None:
    with pytest.raises(ToolSchemaError):
        check_schema(schema)


async def test_conservative_identity_denies_declared_requirements() -> None:
    check = ConservativeIdentityCheck()
    anonymous = IdentityContext(
        tenant_id="t",
        workspace_id="w",
        customer_ref=None,
        identity_level=None,
        ownership_required=False,
    )
    identified = IdentityContext(
        tenant_id="t",
        workspace_id="w",
        customer_ref="customer-1",
        identity_level="T1",
        ownership_required=False,
    )
    owned = IdentityContext(
        tenant_id="t",
        workspace_id="w",
        customer_ref="customer-1",
        identity_level=None,
        ownership_required=True,
    )

    assert (await check.check_identity(anonymous)).allowed
    assert (await check.check_ownership(anonymous)).allowed
    identity = await check.check_identity(identified)
    assert identity.allowed is False and identity.code == "IDENTITY_INSUFFICIENT"
    ownership = await check.check_ownership(owned)
    assert ownership.allowed is False and ownership.code == "RESOURCE_NOT_OWNED"
