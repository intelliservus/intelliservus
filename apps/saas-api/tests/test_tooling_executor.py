from __future__ import annotations

import json
from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.common.config import Settings
from saas_api.common.logging import JsonLogger
from saas_api.database.transaction import tenant_context
from saas_api.modules.outbound import (
    OutboundBlocked,
    OutboundRequest,
    OutboundResponse,
    OutboundTimeout,
)
from saas_api.modules.tooling.chain import TERMINAL_STATES
from saas_api.modules.tooling.executor import ToolExecutor
from saas_api.modules.tooling.repositories import (
    BindingsRepository,
    CredentialsRepository,
    ExecutionsRepository,
    ToolsRepository,
    ToolVersionsRepository,
)
from support import create_tenant, fetch_one

pytestmark = pytest.mark.usefixtures("clean_db")

AGENT_VERSION = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
REQUEST_SCHEMA = {
    "type": "object",
    "properties": {"order_id": {"type": "string"}, "password": {"type": "string"}},
    "required": ["order_id"],
}
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {"id": {"type": "string"}, "status": {"type": "string"}},
    "required": ["id"],
}
RESPONSE_FIELDS = ("id", "status")


class FakeOutbound:
    def __init__(
        self,
        *,
        body: dict[str, Any] | None = None,
        status_code: int = 200,
        error: Exception | None = None,
    ) -> None:
        self.body = body if body is not None else {"id": "A1", "status": "open", "secret": "x"}
        self.status_code = status_code
        self.error = error
        self.sent: list[OutboundRequest] = []
        self.attempts = 0

    async def validate_target(self, url: str) -> tuple[str, ...]:
        return ("93.184.216.34",)

    async def send(self, request: OutboundRequest) -> OutboundResponse:
        self.attempts += 1
        if self.error is not None:
            raise self.error
        self.sent.append(request)
        return OutboundResponse(
            status_code=self.status_code,
            headers={},
            body=json.dumps(self.body).encode(),
            final_url=request.url,
            resolved_ips=("93.184.216.34",),
            redirect_chain=(request.url,),
        )


async def _seed(
    admin_pool: AsyncConnectionPool,
    *,
    risk_level: str = "R0",
    identity_level: str | None = None,
    ownership_required: bool = False,
    with_binding: bool = True,
) -> dict[str, str]:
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
        version = await ToolVersionsRepository(conn).create(
            tool_id=tool.id,
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            method="GET",
            url_template="https://api.example.com/orders/{order_id}",
            request_schema=REQUEST_SCHEMA,
            response_schema=RESPONSE_SCHEMA,
            response_fields=list(RESPONSE_FIELDS),
            risk_level=risk_level,
            identity_level=identity_level,
            ownership_required=ownership_required,
            resource_param=None,
            timeout_ms=1000,
            retry_policy={"max_attempts": 1, "backoff_ms": 0},
            checksum="sha256:test",
            created_by=None,
        )
        if with_binding:
            await BindingsRepository(conn).add(
                agent_version_id=AGENT_VERSION,
                tool_version_id=version.id,
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                risk_level=risk_level,
            )
    return {
        "tenant_id": tenant_id,
        "workspace_id": workspace_id,
        "tool_id": tool.id,
        "version_id": version.id,
    }


def _executor(
    admin_pool: AsyncConnectionPool, settings: Settings, outbound: FakeOutbound
) -> ToolExecutor:
    return ToolExecutor(
        admin_pool,
        settings,
        JsonLogger("test"),
        outbound=outbound,
    )


async def _execute(
    executor: ToolExecutor,
    seed: dict[str, str],
    *,
    autonomy: str = "A0",
    params: dict[str, Any] | None = None,
    ref: str = "run:1",
) -> Any:
    return await executor.execute(
        tenant_id=seed["tenant_id"],
        workspace_id=seed["workspace_id"],
        agent_version_id=AGENT_VERSION,
        autonomy=autonomy,
        tool_version_id=seed["version_id"],
        params={"order_id": "A1"} if params is None else params,
        business_action_ref=ref,
        agent_run_id=None,
        trace_id="trace-1",
    )


async def test_success_is_whitelisted_and_replayed(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool)
    outbound = FakeOutbound()
    executor = _executor(admin_pool, settings, outbound)

    first = await _execute(executor, seed)
    second = await _execute(executor, seed)

    assert first.success
    assert first.execution is not None and first.execution.state == "SUCCEEDED"
    assert first.result == {
        "executionId": first.execution.id,
        "result": {"id": "A1", "status": "open"},
    }
    assert len(outbound.sent) == 1
    assert second.execution is not None
    assert second.execution.id == first.execution.id
    assert len(outbound.sent) == 1


async def test_concurrent_duplicate_requests_execute_once(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    import asyncio

    seed = await _seed(admin_pool)
    outbound = FakeOutbound()
    executor = _executor(admin_pool, settings, outbound)

    first, second = await asyncio.gather(
        _execute(executor, seed), _execute(executor, seed)
    )

    assert outbound.attempts == 1
    assert {first.error_code, second.error_code} <= {None, "IDEMPOTENCY_CONFLICT"}
    assert any(outcome.success for outcome in (first, second))


async def test_a0_write_is_mocked_without_network(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool, risk_level="R2")
    outbound = FakeOutbound()
    outcome = await _execute(_executor(admin_pool, settings, outbound), seed)

    assert outcome.success
    assert outcome.execution is not None
    assert outcome.execution.state == "MOCKED"
    assert outbound.sent == []
    assert outcome.result is not None and outcome.result["result"]["kind"] == "plan"


@pytest.mark.parametrize(
    ("risk", "autonomy", "code", "step"),
    [
        ("R3", "A0", "RISK_NOT_ALLOWED", 6),
        ("R2", "A1", "CONFIRMATION_REQUIRED", 7),
        ("R3", "A2", "RISK_NOT_ALLOWED", 6),
    ],
)
async def test_risk_matrix_blocks_before_network(
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    risk: str,
    autonomy: str,
    code: str,
    step: int,
) -> None:
    seed = await _seed(admin_pool, risk_level=risk)
    outbound = FakeOutbound()
    outcome = await _execute(
        _executor(admin_pool, settings, outbound), seed, autonomy=autonomy
    )

    assert not outcome.success
    assert outcome.error_code == code
    assert outcome.execution is not None
    expected_state = "NEEDS_CONFIRMATION" if code == "CONFIRMATION_REQUIRED" else "DENIED"
    assert outcome.execution.state == expected_state
    assert outcome.execution.step == step
    assert outbound.sent == []
    if code != "CONFIRMATION_REQUIRED":
        audit = await fetch_one(
            admin_pool,
            "SELECT decision FROM audit.audit_logs WHERE action = 'tool.execute'",
        )
        assert audit is not None and audit["decision"] == "deny"


async def test_identity_requirement_is_conservatively_denied(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool, identity_level="T1")
    outbound = FakeOutbound()
    outcome = await _execute(_executor(admin_pool, settings, outbound), seed)

    assert outcome.error_code == "IDENTITY_INSUFFICIENT"
    assert outcome.execution is not None and outcome.execution.step == 4
    assert outbound.sent == []


async def test_invalid_params_are_rejected(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool)
    outbound = FakeOutbound()
    outcome = await _execute(
        _executor(admin_pool, settings, outbound), seed, params={}
    )

    assert outcome.error_code == "PARAM_INVALID"
    assert outcome.execution is not None and outcome.execution.step == 8
    assert outbound.sent == []


async def test_timeout_is_never_retried_and_enters_review(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool)
    outbound = FakeOutbound(error=OutboundTimeout())
    executor = _executor(admin_pool, settings, outbound)

    first = await _execute(executor, seed)
    second = await _execute(executor, seed)

    assert first.error_code == "TOOL_TIMEOUT_UNKNOWN"
    assert first.execution is not None
    assert first.execution.state == "TIMEOUT_UNKNOWN"
    assert first.execution.review_status == "pending"
    assert outbound.attempts == 1
    assert second.execution is not None
    assert second.execution.id == first.execution.id
    assert outbound.attempts == 1
    async with tenant_context(admin_pool, seed["tenant_id"]) as conn:
        row = await ExecutionsRepository(conn).find_by_id(first.execution.id)
    assert row is not None and row.state in TERMINAL_STATES


async def test_outbound_block_marks_denied(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool)
    outbound = FakeOutbound(error=OutboundBlocked("OUTBOUND_BLOCKED", "blocked"))
    outcome = await _execute(_executor(admin_pool, settings, outbound), seed)

    assert outcome.error_code == "OUTBOUND_BLOCKED"
    assert outcome.execution is not None and outcome.execution.state == "DENIED"


async def test_invalid_response_schema_fails_without_partial_data(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool)
    outbound = FakeOutbound(body={"status": "open"})
    outcome = await _execute(_executor(admin_pool, settings, outbound), seed)

    assert not outcome.success
    assert outcome.result is None
    assert outcome.execution is not None and outcome.execution.state == "FAILED"
    assert outcome.execution.output_summary == {}


async def test_credential_is_attached_only_for_allowed_host(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool)
    from saas_api.modules.channel_mapping.secrets import SecretStore

    store = SecretStore.from_config(settings.secret_encryption_key)
    assert store is not None
    credential_id = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    ciphertext = store.encrypt(
        scope="tool_credential", ref_key=credential_id, plaintext="secret-value"
    )
    async with tenant_context(admin_pool, seed["tenant_id"]) as conn:
        await CredentialsRepository(conn).create(
            credential_id=credential_id,
            tool_id=seed["tool_id"],
            tenant_id=seed["tenant_id"],
            workspace_id=seed["workspace_id"],
            ciphertext=ciphertext,
            mask="****alue",
            header_name="Authorization",
            header_prefix="Bearer ",
            allowed_host="api.example.com",
            rotated_from=None,
            created_by=None,
        )

    outbound = FakeOutbound()
    outcome = await _execute(
        _executor(admin_pool, settings, outbound),
        seed,
        params={"order_id": "A1", "password": "topsecret"},
    )

    assert outcome.success
    assert outbound.sent[0].headers["Authorization"] == "Bearer secret-value"
    assert outcome.execution is not None
    assert outcome.execution.input_summary["params"]["password"] == "***"
    assert "topsecret" not in json.dumps(outcome.execution.input_summary)


async def test_review_conclusion_is_written_back_and_used_for_replay(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool)
    outbound = FakeOutbound(error=OutboundTimeout())
    executor = _executor(admin_pool, settings, outbound)
    first = await _execute(executor, seed)
    assert first.execution is not None

    reviewed = await executor.record_review(
        tenant_id=seed["tenant_id"],
        execution_id=first.execution.id,
        review_status="confirmed_executed",
        note="upstream shows the order was updated",
    )
    replayed = await _execute(executor, seed)

    assert reviewed.review_status == "confirmed_executed"
    assert reviewed.review_note is not None
    assert replayed.review_status == "confirmed_executed"
    assert replayed.error_code == "TOOL_TIMEOUT_UNKNOWN"
    assert outbound.attempts == 1
    with pytest.raises(ValueError):
        await executor.record_review(
            tenant_id=seed["tenant_id"],
            execution_id=first.execution.id,
            review_status="nonsense",
        )


async def test_revoked_credential_without_replacement_blocks_execution(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool)
    from saas_api.modules.channel_mapping.secrets import SecretStore

    store = SecretStore.from_config(settings.secret_encryption_key)
    assert store is not None
    credential_id = "cccccccc-cccc-cccc-cccc-cccccccccccc"
    ciphertext = store.encrypt(
        scope="tool_credential", ref_key=credential_id, plaintext="revoked-value"
    )
    async with tenant_context(admin_pool, seed["tenant_id"]) as conn:
        repo = CredentialsRepository(conn)
        await repo.create(
            credential_id=credential_id,
            tool_id=seed["tool_id"],
            tenant_id=seed["tenant_id"],
            workspace_id=seed["workspace_id"],
            ciphertext=ciphertext,
            mask="****alue",
            header_name="Authorization",
            header_prefix="Bearer ",
            allowed_host="api.example.com",
            rotated_from=None,
            created_by=None,
        )
        await repo.revoke(credential_id)

    outbound = FakeOutbound()
    outcome = await _execute(_executor(admin_pool, settings, outbound), seed)

    assert outcome.error_code == "IDENTITY_CREDENTIAL_INVALID"
    assert outcome.execution is not None and outcome.execution.state == "DENIED"
    assert outbound.attempts == 0


async def test_missing_binding_is_rejected(
    admin_pool: AsyncConnectionPool, settings: Settings
) -> None:
    seed = await _seed(admin_pool, with_binding=False)
    outbound = FakeOutbound()
    outcome = await _execute(_executor(admin_pool, settings, outbound), seed)

    assert outcome.error_code == "TOOL_NOT_BOUND"
    assert outbound.sent == []
