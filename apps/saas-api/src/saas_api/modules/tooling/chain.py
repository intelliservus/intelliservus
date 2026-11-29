from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..outbound.gateway import OutboundBlocked, OutboundGateway
from .identity import IdentityCheck, IdentityContext
from .model import (
    ALLOW,
    CONFIRMATION_REQUIRED,
    DENY,
    MOCK,
    ToolDefinitionError,
    render_url,
    risk_decision,
)
from .repositories import BindingRecord, ExecutionRecord, ToolRecord, ToolVersionRecord
from .schema import validate_instance

STEP_CODES: dict[int, tuple[str, int]] = {
    1: ("TOOL_NOT_FOUND", 404),
    2: ("TOOL_NOT_BOUND", 403),
    3: ("TOOL_SCOPE_DENIED", 403),
    4: ("IDENTITY_INSUFFICIENT", 403),
    5: ("RESOURCE_NOT_OWNED", 403),
    6: ("RISK_NOT_ALLOWED", 403),
    7: ("CONFIRMATION_REQUIRED", 409),
    8: ("PARAM_INVALID", 400),
    9: ("OUTBOUND_BLOCKED", 403),
    10: ("IDEMPOTENCY_CONFLICT", 409),
}

TERMINAL_STATES = frozenset(
    {"SUCCEEDED", "FAILED", "DENIED", "MOCKED", "CANCELLED", "TIMEOUT_UNKNOWN"}
)


@dataclass(frozen=True)
class Failure:
    step: int
    code: str
    status: int
    details: str | None = None


@dataclass(frozen=True)
class ValidationContext:
    tenant_id: str
    workspace_id: str
    agent_version_id: str
    autonomy: str
    tool: ToolRecord | None
    version: ToolVersionRecord | None
    binding: BindingRecord | None
    params: dict[str, Any]
    customer_ref: str | None = None
    conversation_id: str | None = None
    resource_ref: str | None = None
    existing: ExecutionRecord | None = None
    approved: bool = False


@dataclass(frozen=True)
class ChainResult:
    failure: Failure | None
    mode: str | None
    replay: ExecutionRecord | None
    rendered_url: str | None


def failure(step: int, code: str | None = None) -> Failure:
    default_code, status = STEP_CODES[step]
    return Failure(step=step, code=code or default_code, status=status)


async def evaluate(
    context: ValidationContext,
    *,
    identity: IdentityCheck,
    outbound: OutboundGateway,
) -> ChainResult:
    """§9.2 固定顺序；任一步失败立即返回，深层失败不会覆盖浅层错误。"""
    tool = context.tool
    version = context.version

    if tool is None or version is None or tool.status != "active":
        return ChainResult(failure(1), None, None, None)
    if context.binding is None or context.binding.tool_version_id != version.id:
        return ChainResult(failure(2), None, None, None)
    if tool.workspace_id != context.workspace_id or version.workspace_id != context.workspace_id:
        return ChainResult(failure(3), None, None, None)

    resource_ref = context.resource_ref
    if resource_ref is None and version.resource_param:
        raw_resource = context.params.get(version.resource_param)
        if raw_resource is not None:
            resource_ref = str(raw_resource)
    identity_context = IdentityContext(
        tenant_id=context.tenant_id,
        workspace_id=context.workspace_id,
        customer_ref=context.customer_ref,
        identity_level=version.identity_level,
        ownership_required=version.ownership_required,
        conversation_id=context.conversation_id,
        resource_ref=resource_ref,
    )
    identity_decision = await identity.check_identity(identity_context)
    if not identity_decision.allowed:
        return ChainResult(failure(4, identity_decision.code), None, None, None)
    ownership = await identity.check_ownership(identity_context)
    if not ownership.allowed:
        return ChainResult(failure(5, ownership.code), None, None, None)

    mode = risk_decision(version.risk_level, context.autonomy)
    if mode == DENY:
        return ChainResult(failure(6), None, None, None)
    if mode == CONFIRMATION_REQUIRED:
        if not context.approved:
            return ChainResult(failure(7), None, None, None)
        mode = ALLOW

    errors = validate_instance(version.request_schema, context.params)
    if errors:
        return ChainResult(
            Failure(step=8, code="PARAM_INVALID", status=400), None, None, None
        )
    if _contains_url(context.params):
        return ChainResult(failure(8), None, None, None)
    try:
        rendered = render_url(version.url_template, context.params)
    except ToolDefinitionError as exc:
        return ChainResult(
            Failure(step=8, code="PARAM_INVALID", status=400, details=str(exc)), None, None, None
        )

    if mode != MOCK:
        try:
            await outbound.validate_target(rendered)
        except OutboundBlocked as exc:
            return ChainResult(
                Failure(step=9, code=exc.code, status=403), None, None, None
            )

    replay: ExecutionRecord | None = None
    existing = context.existing
    if existing is not None:
        resumable = context.approved and existing.state == "NEEDS_CONFIRMATION"
        if existing.state not in TERMINAL_STATES and not resumable:
            return ChainResult(failure(10), None, None, None)
        if not resumable:
            replay = existing

    return ChainResult(None, mode or ALLOW, replay, rendered)


_URL_SHAPE = re.compile(r"^\s*[a-zA-Z][a-zA-Z0-9+.-]*://")


def _contains_url(value: Any) -> bool:
    if isinstance(value, str):
        return bool(_URL_SHAPE.match(value))
    if isinstance(value, dict):
        return any(_contains_url(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_url(item) for item in value)
    return False
