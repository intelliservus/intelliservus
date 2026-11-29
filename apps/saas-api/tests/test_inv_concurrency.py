from __future__ import annotations

import asyncio
from typing import Any
from uuid import uuid4

import pytest
from psycopg_pool import AsyncConnectionPool
from test_runtime_service import seed_agent, seed_conversation

from saas_api.database.transaction import tenant_context
from saas_api.modules.agent_runtime.delivery import DeliveryRepository
from saas_api.modules.agent_runtime.repositories import (
    AgentRunsRepository,
    StaleRunWrite,
)
from support import create_tenant, execute, fetch_all, fetch_one

pytestmark = pytest.mark.usefixtures("clean_db")


async def _create_runs(
    admin_pool: AsyncConnectionPool,
    tenant: dict[str, Any],
    conversation_id: str,
    agent: dict[str, Any],
    count: int,
) -> list[str]:
    run_ids: list[str] = []
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        repo = AgentRunsRepository(conn)
        for _ in range(count):
            run_id = await repo.create_if_absent(
                tenant_id=tenant["tenant_id"],
                workspace_id=tenant["workspace_ids"][0],
                conversation_id=conversation_id,
                channel_id=None,
                input_message_id=str(uuid4()),
                agent_id=agent["agent_id"],
                agent_version_id=agent["version_id"],
                trace_id="inv",
            )
            assert run_id is not None
            run_ids.append(run_id)
    return run_ids


async def _seed(
    admin_pool: AsyncConnectionPool,
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    tenant = await create_tenant(admin_pool, "INV Tenant", suffixes=("a",))
    agent = await seed_agent(admin_pool, tenant)
    conversation_id = await seed_conversation(admin_pool, tenant)
    return tenant, conversation_id, agent


async def test_inv01_only_one_run_can_claim_per_conversation(
    admin_pool: AsyncConnectionPool,
) -> None:
    tenant, conversation_id, agent = await _seed(admin_pool)
    run_ids = await _create_runs(admin_pool, tenant, conversation_id, agent, 50)

    async def claim(run_id: str) -> int | None:
        async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
            return await AgentRunsRepository(conn).claim(
                run_id, worker_id=f"w-{run_id}", lease_seconds=60
            )

    results = await asyncio.gather(*(claim(run_id) for run_id in run_ids))

    assert sum(1 for token in results if token is not None) == 1
    running = await fetch_one(
        admin_pool,
        "SELECT count(*) AS total FROM agent.agent_runs WHERE state = 'running'",
    )
    assert running == {"total": 1}


async def test_inv02_takeover_rejects_stale_completion(
    admin_pool: AsyncConnectionPool,
) -> None:
    tenant, conversation_id, agent = await _seed(admin_pool)
    run_id = (await _create_runs(admin_pool, tenant, conversation_id, agent, 1))[0]
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        token = await AgentRunsRepository(conn).claim(run_id, worker_id="w1")
    assert token is not None

    await execute(
        admin_pool,
        "UPDATE support.conversations SET ai_status = 'pending_handoff', "
        "handoff_status = 'pending' WHERE id = %s",
        [conversation_id],
    )
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        await AgentRunsRepository(conn).cancel_active_for_conversation(conversation_id)

    with pytest.raises(StaleRunWrite):
        async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
            await AgentRunsRepository(conn).mark_succeeded(
                run_id,
                output_draft="不应写入",
                model="fake",
                input_tokens=1,
                output_tokens=1,
                context_truncated=False,
                truncated_messages=0,
                citations=[],
                retrieval={},
                token=token,
            )
    run = await fetch_one(admin_pool, "SELECT state FROM agent.agent_runs")
    assert run == {"state": "cancelled"}
    drafts = await fetch_all(admin_pool, "SELECT 1 FROM agent.reply_drafts")
    assert drafts == []


class _BlockingModel:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.calls = 0

    async def complete(self, request: Any) -> Any:
        from saas_api.modules.model_gateway.providers import ChatResult

        self.calls += 1
        self.started.set()
        await self.release.wait()
        return ChatResult(
            text="建议回复", model="fake", input_tokens=1, output_tokens=1
        )


async def test_inv02_service_takeover_suppresses_draft(
    admin_pool: AsyncConnectionPool, settings: Any
) -> None:
    import io

    from test_autonomy_delivery import FakeSender
    from test_autonomy_run_integration import _seed_agent
    from test_runtime_service import run_event

    from saas_api.common.logging import JsonLogger
    from saas_api.modules.agent_runtime.delivery import DraftService
    from saas_api.modules.agent_runtime.service import AgentRunService

    tenant, conversation_id, _ = await _seed(admin_pool)
    agent = await _seed_agent(admin_pool, tenant, "A1")
    model = _BlockingModel()
    sender = FakeSender()
    drafts = DraftService(
        admin_pool, settings, JsonLogger("test", io.StringIO()), reply_sender=sender  # type: ignore[arg-type]
    )
    service = AgentRunService(
        admin_pool,
        settings,
        JsonLogger("test", io.StringIO()),
        model_client=model,  # type: ignore[arg-type]
        draft_service=drafts,
    )
    task = asyncio.create_task(
        service.handle_requested(
            run_event(
                tenant, conversation_id=conversation_id, agent_id=agent["agent_id"]
            )
        )
    )
    await asyncio.wait_for(model.started.wait(), timeout=5)
    await execute(
        admin_pool,
        "UPDATE support.conversations SET ai_status = 'pending_handoff', "
        "handoff_status = 'pending' WHERE id = %s",
        [conversation_id],
    )
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        await AgentRunsRepository(conn).cancel_active_for_conversation(conversation_id)
    model.release.set()
    outcome = await asyncio.wait_for(task, timeout=5)

    assert outcome == "stale"
    assert await fetch_all(admin_pool, "SELECT 1 FROM agent.reply_drafts") == []
    assert sender.sent == []


async def test_inv03_expired_lease_reclaims_and_rejects_old_writer(
    admin_pool: AsyncConnectionPool,
) -> None:
    tenant, conversation_id, agent = await _seed(admin_pool)
    run_id = (await _create_runs(admin_pool, tenant, conversation_id, agent, 1))[0]
    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        token = await AgentRunsRepository(conn).claim(run_id, worker_id="w1")
    assert token is not None
    await execute(
        admin_pool,
        "UPDATE agent.agent_runs SET lease_until = now() - interval '1 minute'",
    )

    async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
        reclaimed = await AgentRunsRepository(conn).reclaim_expired()

    assert reclaimed == 1
    run = await fetch_one(
        admin_pool, "SELECT state, error_code FROM agent.agent_runs"
    )
    assert run == {"state": "failed", "error_code": "RUN_TIMEOUT"}
    with pytest.raises(StaleRunWrite):
        async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
            await AgentRunsRepository(conn).mark_succeeded(
                run_id,
                output_draft="late",
                model="fake",
                input_tokens=1,
                output_tokens=1,
                context_truncated=False,
                truncated_messages=0,
                citations=[],
                retrieval={},
                token=token,
            )


async def test_inv04_duplicate_message_creates_one_run(
    admin_pool: AsyncConnectionPool,
) -> None:
    tenant, conversation_id, agent = await _seed(admin_pool)
    message_id = str(uuid4())

    async def create() -> str | None:
        async with tenant_context(admin_pool, tenant["tenant_id"]) as conn:
            return await AgentRunsRepository(conn).create_if_absent(
                tenant_id=tenant["tenant_id"],
                workspace_id=tenant["workspace_ids"][0],
                conversation_id=conversation_id,
                channel_id=None,
                input_message_id=message_id,
                agent_id=agent["agent_id"],
                agent_version_id=agent["version_id"],
                trace_id="inv",
            )

    results = await asyncio.gather(*(create() for _ in range(10)))

    assert sum(1 for item in results if item is not None) == 1
    runs = await fetch_all(admin_pool, "SELECT id FROM agent.agent_runs")
    assert len(runs) == 1


async def test_inv05_conversation_cas_allows_single_winner(
    admin_pool: AsyncConnectionPool,
) -> None:
    tenant, conversation_id, _ = await _seed(admin_pool)
    await execute(
        admin_pool,
        "UPDATE support.conversations SET ai_status = 'ai_replied', state_version = 0 "
        "WHERE id = %s",
        [conversation_id],
    )

    async def mark() -> bool:
        return await DeliveryRepository(admin_pool).mark_ai_replied(
            tenant["tenant_id"], conversation_id, 0
        )

    results = await asyncio.gather(*(mark() for _ in range(2)))

    assert sum(1 for item in results if item) == 1
