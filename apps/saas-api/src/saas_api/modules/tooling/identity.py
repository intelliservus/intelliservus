from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class IdentityContext:
    tenant_id: str
    workspace_id: str
    customer_ref: str | None
    identity_level: str | None
    ownership_required: bool
    conversation_id: str | None = None
    resource_ref: str | None = None


@dataclass(frozen=True)
class IdentityDecision:
    allowed: bool
    code: str | None = None

    @classmethod
    def allow(cls) -> IdentityDecision:
        return cls(allowed=True)

    @classmethod
    def deny(cls, code: str) -> IdentityDecision:
        return cls(allowed=False, code=code)


class IdentityCheck(Protocol):
    """客户身份校验端口；0012 用真实 T0–T3 与资源归属实现替换。"""

    async def check_identity(self, context: IdentityContext) -> IdentityDecision: ...

    async def check_ownership(self, context: IdentityContext) -> IdentityDecision: ...


class ConservativeIdentityCheck:
    """没有客户身份能力时的保守实现：声明需要就拒绝，未声明则放行。"""

    async def check_identity(self, context: IdentityContext) -> IdentityDecision:
        if context.identity_level is not None:
            return IdentityDecision.deny("IDENTITY_INSUFFICIENT")
        return IdentityDecision.allow()

    async def check_ownership(self, context: IdentityContext) -> IdentityDecision:
        if context.ownership_required:
            return IdentityDecision.deny("RESOURCE_NOT_OWNED")
        return IdentityDecision.allow()
