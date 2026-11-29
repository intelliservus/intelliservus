from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from saas_api.modules.tooling.chain import ValidationContext, evaluate
from saas_api.modules.tooling.identity import IdentityDecision
from saas_api.modules.tooling.outbound import OutboundBlocked
from saas_api.modules.tooling.repositories import (
    BindingRecord,
    ExecutionRecord,
    ToolRecord,
    ToolVersionRecord,
)

NOW = datetime.now(UTC)
TENANT = "11111111-1111-1111-1111-111111111111"
WORKSPACE = "22222222-2222-2222-2222-222222222222"
AGENT_VERSION = "33333333-3333-3333-3333-333333333333"
VERSION_ID = "44444444-4444-4444-4444-444444444444"

PARAMS_SCHEMA = {
    "type": "object",
    "properties": {"order_id": {"type": "string"}},
    "required": ["order_id"],
    "additionalProperties": False,
}


class FakeIdentity:
    def __init__(
        self, *, identity_code: str | None = None, ownership_code: str | None = None
    ) -> None:
        self.identity_code = identity_code
        self.ownership_code = ownership_code

    async def check_identity(self, _context: Any) -> IdentityDecision:
        if self.identity_code:
            return IdentityDecision.deny(self.identity_code)
        return IdentityDecision.allow()

    async def check_ownership(self, _context: Any) -> IdentityDecision:
        if self.ownership_code:
            return IdentityDecision.deny(self.ownership_code)
        return IdentityDecision.allow()


class FakeOutbound:
    def __init__(self, *, code: str | None = None) -> None:
        self.code = code
        self.calls: list[str] = []

    async def validate_target(self, url: str) -> tuple[str, ...]:
        self.calls.append(url)
        if self.code:
            raise OutboundBlocked(self.code, "blocked")
        return ("93.184.216.34",)


def _tool(**overrides: Any) -> ToolRecord:
    values: dict[str, Any] = {
        "id": "tool-1",
        "tenant_id": TENANT,
        "workspace_id": WORKSPACE,
        "name": "orders",
        "description": None,
        "status": "active",
        "created_at": NOW,
    }
    values.update(overrides)
    return ToolRecord(**values)


def _version(**overrides: Any) -> ToolVersionRecord:
    values: dict[str, Any] = {
        "id": VERSION_ID,
        "tool_id": "tool-1",
        "tenant_id": TENANT,
        "workspace_id": WORKSPACE,
        "version_no": 1,
        "method": "GET",
        "url_template": "https://api.example.com/orders/{order_id}",
        "request_schema": PARAMS_SCHEMA,
        "response_schema": {"type": "object"},
        "response_fields": ("id",),
        "risk_level": "R0",
        "identity_level": None,
        "ownership_required": False,
        "resource_param": None,
        "timeout_ms": 15000,
        "retry_policy": {"max_attempts": 1, "backoff_ms": 0},
        "checksum": "sha256:test",
        "created_at": NOW,
    }
    values.update(overrides)
    return ToolVersionRecord(**values)


def _binding(**overrides: Any) -> BindingRecord:
    values: dict[str, Any] = {
        "agent_version_id": AGENT_VERSION,
        "tool_version_id": VERSION_ID,
        "tenant_id": TENANT,
        "workspace_id": WORKSPACE,
        "risk_level": "R0",
    }
    values.update(overrides)
    return BindingRecord(**values)


def _execution(**overrides: Any) -> ExecutionRecord:
    values: dict[str, Any] = {
        "id": "exec-1",
        "tenant_id": TENANT,
        "workspace_id": WORKSPACE,
        "agent_run_id": None,
        "conversation_id": None,
        "tool_version_id": VERSION_ID,
        "idempotency_key": "key",
        "state": "REQUESTED",
        "step": None,
        "deny_code": None,
        "input_summary": {},
        "output_summary": {},
        "latency_ms": None,
        "response_bytes": None,
        "trace_id": None,
        "is_test": False,
        "review_status": "none",
        "review_note": None,
        "created_at": NOW,
        "finished_at": None,
    }
    values.update(overrides)
    return ExecutionRecord(**values)


def _context(**overrides: Any) -> ValidationContext:
    values: dict[str, Any] = {
        "tenant_id": TENANT,
        "workspace_id": WORKSPACE,
        "agent_version_id": AGENT_VERSION,
        "autonomy": "A0",
        "tool": _tool(),
        "version": _version(),
        "binding": _binding(),
        "params": {"order_id": "A1"},
    }
    values.update(overrides)
    return ValidationContext(**values)


async def _run(
    context: ValidationContext,
    identity: FakeIdentity | None = None,
    outbound: Any = None,
) -> Any:
    return await evaluate(
        context, identity=identity or FakeIdentity(), outbound=outbound or FakeOutbound()
    )


async def test_each_step_returns_its_own_code() -> None:
    step1 = await _run(_context(tool=None))
    step2 = await _run(_context(binding=None))
    step3 = await _run(_context(tool=_tool(workspace_id="other")))
    step4 = await _run(_context(), identity=FakeIdentity(identity_code="IDENTITY_INSUFFICIENT"))
    step5 = await _run(_context(), identity=FakeIdentity(ownership_code="RESOURCE_NOT_OWNED"))
    step6 = await _run(_context(version=_version(risk_level="R3")))
    step7 = await _run(_context(version=_version(risk_level="R2"), autonomy="A1"))
    step8 = await _run(_context(params={}))
    url_param = await _run(
        _context(params={"order_id": "https://evil.example/orders"})
    )
    step9 = await _run(_context(), outbound=FakeOutbound(code="OUTBOUND_BLOCKED"))
    step10 = await _run(_context(existing=_execution(state="REQUESTED")))

    assert [(r.failure.step, r.failure.code) for r in (step1, step2, step3)] == [
        (1, "TOOL_NOT_FOUND"),
        (2, "TOOL_NOT_BOUND"),
        (3, "TOOL_SCOPE_DENIED"),
    ]
    assert (step4.failure.step, step4.failure.code) == (4, "IDENTITY_INSUFFICIENT")
    assert (step5.failure.step, step5.failure.code) == (5, "RESOURCE_NOT_OWNED")
    assert (step6.failure.step, step6.failure.code) == (6, "RISK_NOT_ALLOWED")
    assert (step7.failure.step, step7.failure.code) == (7, "CONFIRMATION_REQUIRED")
    assert (step8.failure.step, step8.failure.code) == (8, "PARAM_INVALID")
    assert (url_param.failure.step, url_param.failure.code) == (8, "PARAM_INVALID")
    assert (step9.failure.step, step9.failure.code) == (9, "OUTBOUND_BLOCKED")
    assert (step10.failure.step, step10.failure.code) == (10, "IDEMPOTENCY_CONFLICT")


async def test_earlier_failure_wins_over_later_ones() -> None:
    disabled_and_bad = await _run(
        _context(tool=_tool(status="disabled"), params={})
    )
    unbound_and_high_risk = await _run(
        _context(binding=None, version=_version(risk_level="R3"))
    )

    assert disabled_and_bad.failure is not None
    assert disabled_and_bad.failure.step == 1
    assert unbound_and_high_risk.failure is not None
    assert unbound_and_high_risk.failure.step == 2


async def test_mock_mode_skips_outbound_check() -> None:
    outbound = FakeOutbound()
    result = await _run(
        _context(version=_version(risk_level="R2"), autonomy="A0"),
        outbound=outbound,
    )

    assert result.failure is None
    assert result.mode == "MOCK"
    assert outbound.calls == []
    assert result.rendered_url == "https://api.example.com/orders/A1"


async def test_allowed_mode_checks_outbound_target() -> None:
    outbound = FakeOutbound()
    result = await _run(_context(), outbound=outbound)

    assert result.failure is None
    assert outbound.calls == ["https://api.example.com/orders/A1"]


async def test_terminal_execution_is_replayed_without_reexecution() -> None:
    existing = _execution(state="SUCCEEDED")
    result = await _run(_context(existing=existing))

    assert result.failure is None
    assert result.replay is existing
