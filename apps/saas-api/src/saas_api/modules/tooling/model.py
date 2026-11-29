from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote, urlsplit

RISK_LEVELS = ("R0", "R1", "R2", "R3")
IDENTITY_LEVELS = ("T0", "T1", "T2", "T3")
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
TOOL_STATUSES = ("active", "disabled", "archived")
AUTONOMY_LEVELS = ("A0", "A1", "A2")

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443}

# 风险矩阵判定结果。MOCK 只记录计划，DENY 直接拒绝，CONFIRMATION_REQUIRED 等待 0014 的确认流。
ALLOW = "ALLOW"
MOCK = "MOCK"
CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
DENY = "DENY"

_PLACEHOLDER = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


class ToolDefinitionError(ValueError):
    """工具定义非法。"""


def validate_url_template(template: str) -> tuple[str, ...]:
    """主机与 scheme 必须是静态值；变量只允许出现在路径与查询串。"""
    if not isinstance(template, str) or not template.strip():
        raise ToolDefinitionError("url_template must be a non-empty string")
    parsed = urlsplit(template.strip())
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise ToolDefinitionError("url_template must use http or https")
    if parsed.port not in ALLOWED_PORTS:
        raise ToolDefinitionError("url_template must use port 80 or 443")
    if not parsed.hostname:
        raise ToolDefinitionError("url_template must include a host")
    if "{" in parsed.netloc or "}" in parsed.netloc:
        raise ToolDefinitionError("url_template host cannot be templated")
    if parsed.username or parsed.password:
        raise ToolDefinitionError("url_template cannot embed credentials")
    if parsed.fragment:
        raise ToolDefinitionError("url_template cannot include a fragment")

    names = tuple(_PLACEHOLDER.findall(template))
    stripped = _PLACEHOLDER.sub("", template)
    if "{" in stripped or "}" in stripped:
        raise ToolDefinitionError("url_template contains an invalid placeholder")
    return names


def render_url(template: str, params: dict[str, object]) -> str:
    names = validate_url_template(template)
    missing = [name for name in names if name not in params]
    if missing:
        raise ToolDefinitionError(f"missing url params: {', '.join(sorted(missing))}")

    def _replace(match: re.Match[str]) -> str:
        return quote(str(params[match.group(1)]), safe="")

    return _PLACEHOLDER.sub(_replace, template)


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def checksum(payload: Mapping[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def idempotency_key(
    *,
    tenant_id: str,
    workspace_id: str,
    tool_version_id: str,
    business_action_ref: str,
    params: dict[str, object],
) -> str:
    material = "|".join(
        [
            tenant_id,
            workspace_id,
            tool_version_id,
            business_action_ref,
            canonical_json(params),
        ]
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def risk_decision(risk_level: str, autonomy: str) -> str:
    """§9.3 矩阵的下限判定；工具可另行配置更严格策略。"""
    if risk_level not in RISK_LEVELS or autonomy not in AUTONOMY_LEVELS:
        return DENY
    if risk_level in ("R0", "R1"):
        return ALLOW
    if risk_level == "R2":
        return {"A0": MOCK, "A1": CONFIRMATION_REQUIRED, "A2": ALLOW}[autonomy]
    return {"A0": DENY, "A1": CONFIRMATION_REQUIRED, "A2": DENY}[autonomy]
