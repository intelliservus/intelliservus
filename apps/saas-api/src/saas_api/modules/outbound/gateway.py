from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

Profile = Literal["tenant", "platform"]


class OutboundBlocked(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class OutboundTimeout(OutboundBlocked):
    def __init__(self, message: str = "outbound request timed out") -> None:
        super().__init__("TOOL_TIMEOUT_UNKNOWN", message)


class OutboundLimited(OutboundBlocked):
    def __init__(self, retry_after_ms: int = 1000) -> None:
        super().__init__("RATE_LIMITED", "outbound rate limit exceeded")
        self.retry_after_ms = retry_after_ms


@dataclass(frozen=True)
class OutboundRequest:
    tenant_id: str
    workspace_id: str
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes | None = None
    timeout_ms: int = 15000
    max_bytes: int = 5 * 1024 * 1024
    max_redirects: int = 5
    agent_run_id: str | None = None
    execution_id: str | None = None
    module: str = "unknown"
    profile: Profile = "tenant"


@dataclass(frozen=True)
class OutboundResponse:
    status_code: int
    headers: dict[str, str]
    body: bytes
    final_url: str
    resolved_ips: tuple[str, ...]
    redirect_chain: tuple[str, ...]


class OutboundGateway(Protocol):
    async def send(self, request: OutboundRequest) -> OutboundResponse: ...

    async def validate_target(
        self, url: str, *, profile: Profile = "tenant"
    ) -> tuple[str, ...]: ...
