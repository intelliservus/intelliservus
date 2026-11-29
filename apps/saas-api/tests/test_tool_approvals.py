from __future__ import annotations

import io
from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool
from test_tooling_executor import FakeOutbound, _seed

from saas_api.common.config import Settings
from saas_api.common.errors import AppError
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.auth.principal import AuthenticatedUser
from saas_api.modules.tooling.executor import ToolExecutor
from saas_api.modules.tooling.repositories import ApprovalsRepository
from saas_api.modules.tooling.service import ToolingService
from support import execute, fetch_one

pytestmark = pytest.mark.usefixtures("clean_db")


def _executor(
    admin_pool: AsyncConnectionPool, settings: Settings, outbound: FakeOutbound
) -> ToolExecutor:
    return ToolExecutor(
        admin_pool, settings, JsonLogger("test", io.StringIO()), outbound=outbound
    )


def _principal(tenant_id: str) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id="11111111-1111-1111-1111-111111111111",
        scope="tenant",
        tenant_id=tenant_id,
        permissions=["tool:read", "tool:approve"],
        jti="test",
    )


async def _confirm(
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    seed: dict[str, str],
) -> tuple[Any, FakeOutbound, ToolExecutor]:
    outbound = FakeOutbound()
    executor = _executor(admin_pool, settings, outbound)
    outcome = await executor.execute(
        tenant_id=seed["tenant_id"],
        workspace_id=seed["workspace_id"],
        agent_version_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        autonomy="A1",
        tool_version_id=seed["version_id"],
        params={"order_id": "A1"},
        business_action_ref="run:1",
    )
    return outcome, outbound, executor


async def test_a1_write_tool_waits_for_approval(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool, risk_level="R2")

    outcome, outbound, _ = await _confirm(admin_pool, settings, seed)

    assert outcome.error_code == "CONFIRMATION_REQUIRED"
    assert outcome.status == 409
    assert outcome.execution is not None
    assert outcome.execution.state == "NEEDS_CONFIRMATION"
    assert outbound.attempts == 0
    approval = await fetch_one(
        admin_pool, "SELECT state, risk_level FROM tooling.tool_approvals"
    )
    assert approval == {"state": "pending", "risk_level": "R2"}


async def test_approval_resumes_once(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool, risk_level="R2")
    outcome, outbound, executor = await _confirm(admin_pool, settings, seed)
    assert outcome.execution is not None
    service = ToolingService(
        admin_pool, settings, JsonLogger("test", io.StringIO()), executor=executor
    )

    result = await service.approve_execution(
        _principal(seed["tenant_id"]), outcome.execution.id, "looks fine"
    )
    with pytest.raises(AppError) as error:
        await service.approve_execution(
            _principal(seed["tenant_id"]), outcome.execution.id, "again"
        )

    assert result["state"] == "SUCCEEDED"
    assert outbound.attempts == 1
    assert error.value.status == 409
    execution = await fetch_one(
        admin_pool, "SELECT state FROM tooling.tool_executions"
    )
    assert execution == {"state": "SUCCEEDED"}


async def test_rejection_denies_execution(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool, risk_level="R2")
    outcome, outbound, executor = await _confirm(admin_pool, settings, seed)
    assert outcome.execution is not None
    service = ToolingService(
        admin_pool, settings, JsonLogger("test", io.StringIO()), executor=executor
    )

    result = await service.reject_execution(
        _principal(seed["tenant_id"]), outcome.execution.id, "not allowed"
    )

    assert result["state"] == "DENIED"
    assert outbound.attempts == 0


async def test_expired_approval_cannot_resume(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool, risk_level="R2")
    outcome, outbound, executor = await _confirm(admin_pool, settings, seed)
    assert outcome.execution is not None
    await execute(
        admin_pool,
        "UPDATE tooling.tool_approvals SET expires_at = now() - interval '1 minute'",
    )
    async with tenant_context(admin_pool, seed["tenant_id"]) as conn:
        approval = await ApprovalsRepository(conn).decide(
            outcome.execution.id,
            state="approved",
            decided_by=None,
            note=None,
        )
    assert approval is None
    with pytest.raises(RuntimeError):
        await executor.resume(
            tenant_id=seed["tenant_id"], execution_id=outcome.execution.id
        )
    assert outbound.attempts == 0
