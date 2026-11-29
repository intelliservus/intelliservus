from __future__ import annotations

from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.database.transaction import tenant_context
from saas_api.modules.tooling.repositories import (
    BindingsRepository,
    CredentialsRepository,
    ExecutionsRepository,
    ToolsRepository,
    ToolVersionsRepository,
)
from support import create_tenant

pytestmark = pytest.mark.usefixtures("clean_db")

REQUEST_SCHEMA: dict[str, Any] = {"type": "object", "properties": {"id": {"type": "string"}}}
RESPONSE_SCHEMA: dict[str, Any] = {"type": "object"}


async def _seed_tool(pool: AsyncConnectionPool, tenant: dict[str, Any]) -> tuple[str, str]:
    tenant_id = tenant["tenant_id"]
    workspace_id = tenant["workspace_ids"][0]
    async with tenant_context(pool, tenant_id) as conn:
        tool = await ToolsRepository(conn).create(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            name="order-lookup",
            description=None,
            created_by=None,
        )
    return tenant_id, tool.id


async def _create_version(
    pool: AsyncConnectionPool, tenant_id: str, workspace_id: str, tool_id: str
) -> str:
    async with tenant_context(pool, tenant_id) as conn:
        version = await ToolVersionsRepository(conn).create(
            tool_id=tool_id,
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            method="GET",
            url_template="https://api.example.com/orders/{id}",
            request_schema=REQUEST_SCHEMA,
            response_schema=RESPONSE_SCHEMA,
            response_fields=["id", "status"],
            risk_level="R1",
            identity_level=None,
            ownership_required=False,
            resource_param=None,
            timeout_ms=15000,
            retry_policy={"max_attempts": 1},
            checksum="sha256:test",
            created_by=None,
        )
    return version.id


async def test_version_numbers_increment_and_latest_wins(
    admin_pool: AsyncConnectionPool, raw_pool: AsyncConnectionPool
) -> None:
    tenant = await create_tenant(admin_pool, "Tool Tenant", suffixes=("a",))
    tenant_id, tool_id = await _seed_tool(raw_pool, tenant)
    workspace_id = tenant["workspace_ids"][0]

    first = await _create_version(raw_pool, tenant_id, workspace_id, tool_id)
    second = await _create_version(raw_pool, tenant_id, workspace_id, tool_id)

    async with tenant_context(raw_pool, tenant_id) as conn:
        versions = await ToolsRepository(conn).list_versions(tool_id)
        latest = await ToolVersionsRepository(conn).latest(tool_id)
        fetched = await ToolVersionsRepository(conn).find_by_id(first)

    assert [version.version_no for version in versions] == [1, 2]
    assert latest is not None and latest.id == second
    assert fetched is not None and fetched.id == first


async def test_bindings_are_listed_and_deduplicated(
    admin_pool: AsyncConnectionPool, raw_pool: AsyncConnectionPool
) -> None:
    tenant = await create_tenant(admin_pool, "Tool Tenant", suffixes=("a",))
    tenant_id, tool_id = await _seed_tool(raw_pool, tenant)
    version_id = await _create_version(
        raw_pool, tenant_id, tenant["workspace_ids"][0], tool_id
    )
    agent_version_id = "11111111-1111-1111-1111-111111111111"

    async with tenant_context(raw_pool, tenant_id) as conn:
        repo = BindingsRepository(conn)
        for _ in range(2):
            await repo.add(
                agent_version_id=agent_version_id,
                tool_version_id=version_id,
                tenant_id=tenant_id,
                workspace_id=tenant["workspace_ids"][0],
                risk_level="R1",
            )
        bindings = await repo.list_for_version(agent_version_id)
        found = await repo.find(agent_version_id, version_id)

    assert len(bindings) == 1
    assert found is not None and found.risk_level == "R1"


async def test_credential_rotation_and_revocation(
    admin_pool: AsyncConnectionPool, raw_pool: AsyncConnectionPool
) -> None:
    tenant = await create_tenant(admin_pool, "Tool Tenant", suffixes=("a",))
    tenant_id, tool_id = await _seed_tool(raw_pool, tenant)
    workspace_id = tenant["workspace_ids"][0]

    async with tenant_context(raw_pool, tenant_id) as conn:
        repo = CredentialsRepository(conn)
        old = await repo.create(
            tool_id=tool_id,
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            ciphertext=b"old",
            mask="****1111",
            header_name="Authorization",
            header_prefix="Bearer ",
            allowed_host="api.example.com",
            rotated_from=None,
            created_by=None,
        )
        await repo.mark_rotating(old.id)
        new = await repo.create(
            tool_id=tool_id,
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            ciphertext=b"new",
            mask="****2222",
            header_name="Authorization",
            header_prefix="Bearer ",
            allowed_host="api.example.com",
            rotated_from=old.id,
            created_by=None,
        )
        assert (await repo.find_active(tool_id)).id == new.id  # type: ignore[union-attr]
        assert (await repo.find_for_execution(tool_id)).id == new.id  # type: ignore[union-attr]
        await repo.revoke(new.id)
        rotating = await repo.find_for_execution(tool_id)

    assert rotating is not None and rotating.id == old.id
    assert await _ciphertext(raw_pool, tenant_id, new.id) == b"new"


async def _ciphertext(pool: AsyncConnectionPool, tenant_id: str, credential_id: str) -> bytes:
    async with tenant_context(pool, tenant_id) as conn:
        value = await CredentialsRepository(conn).find_ciphertext(credential_id)
    assert value is not None
    return value


async def test_execution_insert_is_single_flight(
    admin_pool: AsyncConnectionPool, raw_pool: AsyncConnectionPool
) -> None:
    tenant = await create_tenant(admin_pool, "Tool Tenant", suffixes=("a",))
    tenant_id, tool_id = await _seed_tool(raw_pool, tenant)
    version_id = await _create_version(
        raw_pool, tenant_id, tenant["workspace_ids"][0], tool_id
    )

    async with tenant_context(raw_pool, tenant_id) as conn:
        repo = ExecutionsRepository(conn)
        created = await repo.insert_requested(
            tenant_id=tenant_id,
            workspace_id=tenant["workspace_ids"][0],
            agent_run_id=None,
            conversation_id=None,
            tool_version_id=version_id,
            idempotency_key="key-1",
            input_summary={"params": {"id": "A1"}},
            trace_id="trace-1",
            is_test=False,
        )
        duplicate = await repo.insert_requested(
            tenant_id=tenant_id,
            workspace_id=tenant["workspace_ids"][0],
            agent_run_id=None,
            conversation_id=None,
            tool_version_id=version_id,
            idempotency_key="key-1",
            input_summary={"params": {"id": "A1"}},
            trace_id="trace-1",
            is_test=False,
        )
        assert created is not None
        assert duplicate is None
        existing = await repo.find_by_key(version_id, "key-1")
        assert existing is not None
        finished = await repo.mark_state(
            existing.id,
            "SUCCEEDED",
            step=10,
            output_summary={"ok": True},
            latency_ms=15,
            response_bytes=32,
            finished=True,
        )

    assert finished is not None
    assert finished.state == "SUCCEEDED"
    assert finished.finished_at is not None
