from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from psycopg_pool import AsyncConnectionPool

from support import auth, create_tenant, execute, login_tenant_member

PATH = "/api/v1/agent-runs/{}/trace"


async def seed_trace_run(
    pool: AsyncConnectionPool, tenant: dict[str, Any]
) -> dict[str, str]:
    tenant_id = tenant["tenant_id"]
    workspace_id = tenant["workspace_ids"][0]
    agent_id = str(uuid4())
    version_id = str(uuid4())
    conversation_id = str(uuid4())
    message_id = str(uuid4())
    outbound_message_id = str(uuid4())
    delivery_id = str(uuid4())
    event_id = str(uuid4())
    run_id = str(uuid4())
    tool_id = str(uuid4())
    tool_version_id = str(uuid4())
    execution_id = str(uuid4())
    draft_id = str(uuid4())
    trace_id = "trace-full-chain"

    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO integration.webhook_deliveries
              (id, provider, account_id, delivery_key, event_type)
            VALUES (%s, 'chatwoot', '1', 'delivery-1', 'message_created')
            """,
            [delivery_id],
        )
        await conn.execute(
            """
            INSERT INTO support.support_events
              (id, delivery_id, tenant_id, workspace_id, event_type, payload,
               status, trace_id)
            VALUES (%s, %s, %s, %s, 'message_created', '{}'::jsonb,
                    'published', %s)
            """,
            [event_id, delivery_id, tenant_id, workspace_id, trace_id],
        )
        await conn.execute(
            """
            INSERT INTO support.conversations
              (id, tenant_id, workspace_id, external_id, ai_status, state_version)
            VALUES (%s, %s, %s, 'conversation-1', 'ai_replied', 3)
            """,
            [conversation_id, tenant_id, workspace_id],
        )
        await conn.execute(
            """
            INSERT INTO support.messages
              (id, tenant_id, workspace_id, conversation_id, external_id,
               direction, content_ref, sender_type)
            VALUES (%s, %s, %s, %s, 'message-in-1', 'inbound', 'sha256:in', 'contact')
            """,
            [message_id, tenant_id, workspace_id, conversation_id],
        )
        await conn.execute(
            """
            INSERT INTO support.messages
              (id, tenant_id, workspace_id, conversation_id, external_id,
               direction, content_ref, sender_type, is_ai)
            VALUES (%s, %s, %s, %s, 'message-out-1', 'outbound',
                    'sha256:out', 'user', true)
            """,
            [outbound_message_id, tenant_id, workspace_id, conversation_id],
        )
        await conn.execute(
            """
            INSERT INTO integration.message_processing_records
              (id, tenant_id, workspace_id, message_id, processing_type, status)
            VALUES (%s, %s, %s, %s, 'agent_run', 'completed')
            """,
            [str(uuid4()), tenant_id, workspace_id, message_id],
        )
        await conn.execute(
            """
            INSERT INTO integration.outbox_events
              (event_type, tenant_id, workspace_id, trace_id, occurred_at, payload)
            VALUES ('agent.run.requested', %s, %s, %s, now(), %s::jsonb)
            """,
            [
                tenant_id,
                workspace_id,
                trace_id,
                json.dumps(
                    {"support_event_id": event_id, "message_id": message_id}
                ),
            ],
        )
        await conn.execute(
            """
            INSERT INTO agent.agents (id, tenant_id, workspace_id, name, status)
            VALUES (%s, %s, %s, 'Trace Agent', 'active')
            """,
            [agent_id, tenant_id, workspace_id],
        )
        await conn.execute(
            """
            INSERT INTO agent.agent_versions
              (id, agent_id, tenant_id, workspace_id, version_no, snapshot_json, checksum)
            VALUES (%s, %s, %s, %s, 1, '{}'::jsonb, 'sha256:trace')
            """,
            [version_id, agent_id, tenant_id, workspace_id],
        )
        await conn.execute(
            """
            INSERT INTO agent.agent_runs
              (id, tenant_id, workspace_id, conversation_id, input_message_id,
               agent_id, agent_version_id, state, output_draft, model,
               input_tokens, output_tokens, trace_id, citations, retrieval,
               started_at, finished_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'succeeded', '答复', 'fake-model',
                    10, 20, %s, %s::jsonb, %s::jsonb, now(), now())
            """,
            [
                run_id,
                tenant_id,
                workspace_id,
                conversation_id,
                message_id,
                agent_id,
                version_id,
                trace_id,
                json.dumps(
                    [
                        {
                            "index": 1,
                            "chunkId": str(uuid4()),
                            "documentVersionId": str(uuid4()),
                            "headingPath": "Section",
                            "snippet": "片段",
                            "score": 0.9,
                        }
                    ]
                ),
                json.dumps({"empty": False, "vectorCandidates": 4}),
            ],
        )
        await conn.execute(
            """
            INSERT INTO analytics.usage_ledger
              (tenant_id, workspace_id, agent_id, agent_version_id,
               conversation_id, agent_run_id, provider, model, usage_type,
               quantity, latency_ms)
            VALUES (%s, %s, %s, %s, %s, %s, 'anthropic', 'fake-model',
                    'chat_input', 10, 120)
            """,
            [tenant_id, workspace_id, agent_id, version_id, conversation_id, run_id],
        )
        await conn.execute(
            """
            INSERT INTO tooling.tools (id, tenant_id, workspace_id, name)
            VALUES (%s, %s, %s, 'order-query')
            """,
            [tool_id, tenant_id, workspace_id],
        )
        await conn.execute(
            """
            INSERT INTO tooling.tool_versions
              (id, tool_id, tenant_id, workspace_id, version_no, method,
               url_template, request_schema, response_schema, risk_level, checksum)
            VALUES (%s, %s, %s, %s, 1, 'GET', 'https://api.example.com/orders/{id}',
                    '{}'::jsonb, '{}'::jsonb, 'R1', 'sha256:tool')
            """,
            [tool_version_id, tool_id, tenant_id, workspace_id],
        )
        await conn.execute(
            """
            INSERT INTO tooling.tool_executions
              (id, tenant_id, workspace_id, agent_run_id, conversation_id,
               tool_version_id, idempotency_key, state, latency_ms, trace_id)
            VALUES (%s, %s, %s, %s, %s, %s, 'idem-1', 'SUCCEEDED', 30, %s)
            """,
            [
                execution_id,
                tenant_id,
                workspace_id,
                run_id,
                conversation_id,
                tool_version_id,
                trace_id,
            ],
        )
        await conn.execute(
            """
            INSERT INTO agent.reply_drafts
              (id, tenant_id, workspace_id, conversation_id, agent_run_id,
               content, state, source_autonomy, expires_at, sent_at,
               outbound_message_id)
            VALUES (%s, %s, %s, %s, %s, '答复', 'sent', 'A1',
                    now() + interval '30 minutes', now(), %s)
            """,
            [
                draft_id,
                tenant_id,
                workspace_id,
                conversation_id,
                run_id,
                outbound_message_id,
            ],
        )
    return {
        "run_id": run_id,
        "message_id": message_id,
        "outbound_message_id": outbound_message_id,
        "event_id": event_id,
        "delivery_id": delivery_id,
        "conversation_id": conversation_id,
        "execution_id": execution_id,
    }


async def test_trace_returns_full_chain(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Trace Tenant", suffixes=("a",))
    seeded = await seed_trace_run(admin_pool, tenant)
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="trace@test.local"
    )

    response = await db_call(
        "GET", PATH.format(seeded["run_id"]), headers=auth(token)
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["traceId"] == "trace-full-chain"
    assert data["webhook"]["deliveryId"] == seeded["delivery_id"]
    assert data["webhook"]["supportEventId"] == seeded["event_id"]
    assert data["message"]["id"] == seeded["message_id"]
    assert data["processing"][0]["type"] == "agent_run"
    assert data["conversation"]["stateVersion"] == 3
    assert data["run"]["model"] == "fake-model"
    assert data["modelCalls"][0]["provider"] == "anthropic"
    assert data["modelCalls"][0]["quantity"] == 10
    assert data["retrieval"]["citations"][0]["headingPath"] == "Section"
    assert data["tools"][0]["id"] == seeded["execution_id"]
    assert data["tools"][0]["riskLevel"] == "R1"
    assert data["delivery"]["draftId"]
    assert data["delivery"]["outboundMessageId"] == seeded["outbound_message_id"]


async def test_trace_tolerates_missing_inbound_segments(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Sparse Trace", suffixes=("a",))
    workspace_id = tenant["workspace_ids"][0]
    agent_id = str(uuid4())
    version_id = str(uuid4())
    run_id = str(uuid4())
    async with admin_pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO agent.agents (id, tenant_id, workspace_id, name, status)
            VALUES (%s, %s, %s, 'Sparse Agent', 'active')
            """,
            [agent_id, tenant["tenant_id"], workspace_id],
        )
        await conn.execute(
            """
            INSERT INTO agent.agent_versions
              (id, agent_id, tenant_id, workspace_id, version_no, snapshot_json, checksum)
            VALUES (%s, %s, %s, %s, 1, '{}'::jsonb, 'sha256:sparse')
            """,
            [version_id, agent_id, tenant["tenant_id"], workspace_id],
        )
    await execute(
        admin_pool,
        """
        INSERT INTO agent.agent_runs
          (id, tenant_id, workspace_id, conversation_id, input_message_id,
           agent_id, agent_version_id, state, trace_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'succeeded', 'trace-sparse')
        """,
        [
            run_id,
            tenant["tenant_id"],
            workspace_id,
            str(uuid4()),
            str(uuid4()),
            agent_id,
            version_id,
        ],
    )
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="sparse@test.local"
    )

    response = await db_call("GET", PATH.format(run_id), headers=auth(token))

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["webhook"] is None
    assert data["message"] is None
    assert data["processing"] == []
    assert data["conversation"] is None
    assert data["modelCalls"] == []
    assert data["tools"] == []
    assert data["delivery"] is None


async def test_trace_hides_other_tenant_run(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    owner = await create_tenant(admin_pool, "Trace Owner", suffixes=("a",))
    other = await create_tenant(admin_pool, "Trace Other", suffixes=("a",))
    seeded = await seed_trace_run(admin_pool, owner)
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, other, email="other-trace@test.local"
    )

    response = await db_call(
        "GET", PATH.format(seeded["run_id"]), headers=auth(token)
    )

    assert response.status_code == 404


async def test_trace_requires_authentication(db_call: Any, clean_db: None) -> None:
    response = await db_call("GET", PATH.format(uuid4()))

    assert response.status_code == 401
