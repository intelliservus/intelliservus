from __future__ import annotations

import json
from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.common.config import Settings
from saas_api.common.errors import AppError
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.auth.principal import AuthenticatedUser
from saas_api.modules.tooling.dto import ToolTestRequest
from saas_api.modules.tooling.executor import ToolExecutor
from saas_api.modules.tooling.outbound import (
    OutboundBlocked,
    OutboundRequest,
    OutboundResponse,
)
from saas_api.modules.tooling.repositories import (
    ToolsRepository,
    ToolVersionsRepository,
)
from saas_api.modules.tooling.service import ToolingService
from support import create_tenant, fetch_all, fetch_one

pytestmark = pytest.mark.usefixtures("clean_db")

REQUEST_SCHEMA = {
    "type": "object",
    "properties": {"order_id": {"type": "string"}},
    "required": ["order_id"],
}
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {"id": {"type": "string"}, "status": {"type": "string"}},
    "required": ["id"],
}


class FakeOutbound:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    async def validate_target(self, url: str) -> tuple[str, ...]:
        return ("93.184.216.34",)

    async def send(self, request: OutboundRequest) -> OutboundResponse:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return OutboundResponse(
            status_code=200,
            headers={},
            body=json.dumps({"id": "A1", "status": "open", "internal": "hidden"}).encode(),
            final_url=request.url,
            resolved_ips=("93.184.216.34",),
            redirect_chain=(request.url,),
        )


async def _seed(
    admin_pool: AsyncConnectionPool, *, with_version: bool = True
) -> tuple[dict[str, Any], str]:
    tenant = await create_tenant(admin_pool, "Tool Tenant", suffixes=("a",))
    tenant_id = tenant["tenant_id"]
    workspace_id = tenant["workspace_ids"][0]
    async with tenant_context(admin_pool, tenant_id) as conn:
        tool = await ToolsRepository(conn).create(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            name="orders",
            description=None,
            created_by=None,
        )
        if with_version:
            await ToolVersionsRepository(conn).create(
                tool_id=tool.id,
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                method="GET",
                url_template="https://api.example.com/orders/{order_id}",
                request_schema=REQUEST_SCHEMA,
                response_schema=RESPONSE_SCHEMA,
                response_fields=["id", "status"],
                risk_level="R0",
                identity_level=None,
                ownership_required=False,
                resource_param=None,
                timeout_ms=1000,
                retry_policy={"max_attempts": 1, "backoff_ms": 0},
                checksum="sha256:test",
                created_by=None,
            )
    return tenant, tool.id


def _service(
    admin_pool: AsyncConnectionPool, settings: Settings, outbound: FakeOutbound
) -> ToolingService:
    logger = JsonLogger("test")
    executor = ToolExecutor(admin_pool, settings, logger, outbound=outbound)
    return ToolingService(admin_pool, settings, logger, executor=executor)


def _principal(tenant_id: str) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id="11111111-1111-1111-1111-111111111111",
        scope="tenant",
        tenant_id=tenant_id,
        permissions=["tool:manage"],
        jti="test",
    )


async def test_tool_test_returns_masked_result(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, tool_id = await _seed(admin_pool)
    service = _service(admin_pool, settings, FakeOutbound())

    result = await service.test_tool(
        _principal(tenant["tenant_id"]),
        tool_id,
        ToolTestRequest(params={"order_id": "A1"}),
    )

    assert result["state"] == "SUCCEEDED"
    assert result["result"] == {"id": "A1", "status": "open"}
    executions = await fetch_all(admin_pool, "SELECT * FROM tooling.tool_executions")
    assert len(executions) == 1
    assert executions[0]["is_test"] is True
    assert executions[0]["agent_run_id"] is None


async def test_tool_test_blocked_by_outbound_check(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, tool_id = await _seed(admin_pool)
    service = _service(
        admin_pool,
        settings,
        FakeOutbound(error=OutboundBlocked("OUTBOUND_BLOCKED", "blocked")),
    )

    with pytest.raises(AppError) as error:
        await service.test_tool(
            _principal(tenant["tenant_id"]),
            tool_id,
            ToolTestRequest(params={"order_id": "A1"}),
        )

    assert error.value.code == "OUTBOUND_BLOCKED"
    assert error.value.status == 403
    row = await fetch_one(
        admin_pool,
        "SELECT state, deny_code, is_test FROM tooling.tool_executions LIMIT 1",
    )
    assert row is not None
    assert row["state"] == "DENIED"
    assert row["deny_code"] == "OUTBOUND_BLOCKED"
    assert row["is_test"] is True


async def test_tool_without_version_cannot_be_tested(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    tenant, tool_id = await _seed(admin_pool, with_version=False)
    service = _service(admin_pool, settings, FakeOutbound())

    with pytest.raises(AppError) as error:
        await service.test_tool(
            _principal(tenant["tenant_id"]),
            tool_id,
            ToolTestRequest(params={}),
        )

    assert error.value.status == 400
