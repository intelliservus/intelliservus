from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class CreateToolRequest(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    description: str | None = Field(default=None, max_length=500)


class CreateToolVersionRequest(BaseModel):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    url_template: str = Field(min_length=1, max_length=2000)
    request_schema: dict[str, Any]
    response_schema: dict[str, Any]
    response_fields: list[str] = Field(default_factory=list, max_length=100)
    risk_level: Literal["R0", "R1", "R2", "R3"]
    identity_level: Literal["T0", "T1", "T2", "T3"] | None = None
    ownership_required: bool = False
    resource_param: str | None = Field(default=None, max_length=100)
    timeout_ms: int = Field(default=15000, ge=100, le=60000)
    retry_policy: dict[str, Any] = Field(
        default_factory=lambda: {"max_attempts": 1}
    )


class CreateCredentialRequest(BaseModel):
    secret: str = Field(min_length=1, max_length=4096)
    header_name: str = Field(default="Authorization", min_length=1, max_length=100)
    header_prefix: str = Field(default="Bearer ", max_length=50)
    allowed_host: str = Field(min_length=1, max_length=255)


class ToolTestRequest(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)
    business_action_ref: str = Field(default="tool-test", max_length=200)


class ApprovalDecisionRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class ApprovalRejectionRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
