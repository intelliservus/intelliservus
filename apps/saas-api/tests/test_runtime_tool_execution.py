from __future__ import annotations

import io
import json
from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool
from test_runtime_service import run_event, seed_conversation

from saas_api.common.config import Settings
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.agent_management.repositories import (
    AgentsRepository,
    AgentVersionsRepository,
)
from saas_api.modules.agent_management.snapshot import checksum, normalize
from saas_api.modules.agent_runtime.service import AgentRunService
from saas_api.modules.auth.principal import AuthenticatedUser
from saas_api.modules.model_gateway.providers import (
    ChatResult,
    ToolCall,
)
from saas_api.modules.tooling.executor import ToolExecutor
from saas_api.modules.tooling.outbound import (
    OutboundRequest,
    OutboundResponse,
    OutboundTimeout,
)
from saas_api.modules.tooling.repositories import (
    BindingsRepository,
    ToolsRepository,
    ToolVersionsRepository,
)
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


class ScriptedModel:
    def __init__(self, script: list[ChatResult]) -> None:
        self.script = list(script)
        self.requests: list[Any] = []

    async def complete(self, request: Any) -> ChatResult:
        self.requests.append(request)
        return self.script.pop(0)


class FakeOutbound:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.sent: list[OutboundRequest] = []

    async def validate_target(self, url: str) -> tuple[str, ...]:
        return ("93.184.216.34",)

    async def send(self, request: OutboundRequest) -> OutboundResponse:
        if self.error is not None:
            raise self.error
        self.sent.append(request)
        return OutboundResponse(
            status_code=200,
            headers={},
            body=json.dumps({"id": "A1", "status": "shipped", "internal": "hidden"}).encode(),
            final_url=request.url,
            resolved_ips=("93.184.216.34",),
            redirect_chain=(request.url,),
        )


def _tool_call() -> ChatResult:
    return ChatResult(
        text="",
        model="fake-model",
        input_tokens=10,
        output_tokens=5,
        tool_calls=(
            ToolCall(id="call-1", name="orders", arguments={"order_id": "A1"}),
        ),
        stop_reason="tool_use",
    )


def _text(text: str = "订单已发货") -> ChatResult:
    return ChatResult(
        text=text,
        model="fake-model",
        input_tokens=8,
        output_tokens=4,
        stop_reason="end_turn",
    )


async def seed_tool(
    admin_pool: AsyncConnectionPool, tenant: dict[str, Any], *, risk: str = "R0"
) -> str:
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        tool = await ToolsRepository(conn).create(
            tenant_id=tenant["tenant_id"],
            workspace_id=tenant["workspace_ids"][0],
            name="orders",
            description="查询订单",
            created_by=None,
        )
        version = await ToolVersionsRepository(conn).create(
            tool_id=tool.id,
            tenant_id=tenant["tenant_id"],
            workspace_id=tenant["workspace_ids"][0],
            method="GET",
            url_template="https://api.example.com/orders/{order_id}",
            request_schema=REQUEST_SCHEMA,
            response_schema=RESPONSE_SCHEMA,
            response_fields=["id", "status"],
            risk_level=risk,
            identity_level=None,
            ownership_required=False,
            timeout_ms=1000,
            retry_policy={"max_attempts": 1, "backoff_ms": 0},
            checksum="sha256:test",
            created_by=None,
        )
    return version.id


async def seed_agent_with_tools(
    admin_pool: AsyncConnectionPool,
    tenant: dict[str, Any],
    *,
    tool_version_id: str,
    risk: str = "R0",
) -> dict[str, str]:
    snapshot = normalize(
        {"instructions": "你是客服", "tool_version_ids": [tool_version_id]}
    )
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        agent = await AgentsRepository(conn).create(
            tenant_id=tenant["tenant_id"],
            workspace_id=tenant["workspace_ids"][0],
            name="Support",
            draft_snapshot=snapshot,
        )
        version = await AgentVersionsRepository(conn).create(
            agent_id=agent.id,
            tenant_id=tenant["tenant_id"],
            workspace_id=tenant["workspace_ids"][0],
            version_no=1,
            snapshot=snapshot,
            checksum=checksum(snapshot),
            created_by=None,
        )
        await AgentsRepository(conn).set_active_version(agent.id, version.id)
        await BindingsRepository(conn).add(
            agent_version_id=version.id,
            tool_version_id=tool_version_id,
            tenant_id=tenant["tenant_id"],
            workspace_id=tenant["workspace_ids"][0],
            risk_level=risk,
        )
    return {"agent_id": agent.id, "version_id": version.id}


def service(
    app_pool: AsyncConnectionPool,
    settings: Settings,
    model: ScriptedModel,
    outbound: FakeOutbound,
) -> AgentRunService:
    logger = JsonLogger("test", io.StringIO())
    executor = ToolExecutor(app_pool, settings, logger, outbound=outbound)
    return AgentRunService(
        app_pool,
        settings,
        logger,
        model_client=model,
        tool_executor=executor,
    )


async def _run_case(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    *,
    risk: str,
    outbound: FakeOutbound | None = None,
    model_script: list[ChatResult] | None = None,
) -> tuple[dict[str, Any], ScriptedModel, FakeOutbound]:
    tenant = await create_tenant(admin_pool, "Runtime Tool Tenant", suffixes=("a",))
    version_id = await seed_tool(admin_pool, tenant, risk=risk)
    agent = await seed_agent_with_tools(
        admin_pool, tenant, tool_version_id=version_id, risk=risk
    )
    conversation_id = await seed_conversation(admin_pool, tenant)
    model = ScriptedModel(model_script or [_tool_call(), _text()])
    outbound = outbound or FakeOutbound()
    outcome = await service(app_pool, settings, model, outbound).handle_requested(
        run_event(tenant, conversation_id=conversation_id, agent_id=agent["agent_id"])
    )
    run = await fetch_one(admin_pool, "SELECT * FROM agent.agent_runs")
    assert run is not None
    run["attempt_outcome"] = outcome
    return run, model, outbound


async def test_readonly_tool_executes_and_is_traceable(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
) -> None:
    run, model, outbound = await _run_case(app_pool, admin_pool, settings, risk="R0")

    assert run["attempt_outcome"] == "succeeded"
    assert run["state"] == "succeeded"
    assert run["output_draft"] == "订单已发货"
    assert len(run["tool_calls"]) == 1
    assert run["tool_calls"][0]["name"] == "orders"
    assert run["tool_calls"][0]["state"] == "SUCCEEDED"
    assert len(outbound.sent) == 1
    assert "<tool_results>" in model.requests[1].prompt
    assert "shipped" in model.requests[1].prompt

    executions = await fetch_all(admin_pool, "SELECT * FROM tooling.tool_executions")
    assert len(executions) == 1
    assert executions[0]["state"] == "SUCCEEDED"
    assert str(executions[0]["agent_run_id"]) == str(run["id"])
    assert executions[0]["output_summary"] == {"id": "A1", "status": "shipped"}

    principal = AuthenticatedUser(
        user_id="11111111-1111-1111-1111-111111111111",
        scope="tenant",
        tenant_id=str(run["tenant_id"]),
        permissions=["run:read"],
        jti="test",
    )
    read = await service(app_pool, settings, ScriptedModel([]), FakeOutbound()).get_run(
        principal, str(run["id"])
    )
    assert read["toolCalls"][0]["name"] == "orders"


async def test_a0_write_tool_is_mocked_in_run(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
) -> None:
    run, model, outbound = await _run_case(app_pool, admin_pool, settings, risk="R2")

    assert run["state"] == "succeeded"
    assert run["tool_calls"][0]["state"] == "MOCKED"
    assert outbound.sent == []
    executions = await fetch_all(admin_pool, "SELECT state FROM tooling.tool_executions")
    assert [row["state"] for row in executions] == ["MOCKED"]
    assert '"kind": "plan"' in model.requests[1].prompt


async def test_high_risk_tool_is_denied_but_run_still_answers(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
) -> None:
    run, model, outbound = await _run_case(app_pool, admin_pool, settings, risk="R3")

    assert run["state"] == "succeeded"
    assert run["output_draft"] == "订单已发货"
    assert run["tool_calls"][0]["state"] == "DENIED"
    assert run["tool_calls"][0]["denyCode"] == "RISK_NOT_ALLOWED"
    assert outbound.sent == []
    assert "RISK_NOT_ALLOWED" in model.requests[1].prompt


async def test_timeout_is_marked_unknown_without_retry(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
) -> None:
    outbound = FakeOutbound(error=OutboundTimeout())
    run, model, _ = await _run_case(
        app_pool, admin_pool, settings, risk="R0", outbound=outbound
    )

    assert run["state"] == "succeeded"
    assert run["tool_calls"][0]["state"] == "TIMEOUT_UNKNOWN"
    assert run["tool_calls"][0]["reviewStatus"] == "pending"
    executions = await fetch_all(
        admin_pool, "SELECT state, review_status FROM tooling.tool_executions"
    )
    assert executions == [{"state": "TIMEOUT_UNKNOWN", "review_status": "pending"}]
    assert "TOOL_TIMEOUT_UNKNOWN" in model.requests[1].prompt
