from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from psycopg_pool import AsyncConnectionPool

from support import (
    auth,
    create_tenant,
    execute,
    fetch_all,
    fetch_one,
    insert_returning,
    login_tenant_member,
)

WS_PATH = "/api/v1/workspaces/{}/agents"
AGENT_PATH = "/api/v1/agents/{}"


async def setup_tenant(
    call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    *,
    name: str = "Agent Tenant",
    email: str = "agent-admin@test.local",
) -> tuple[dict[str, Any], str]:
    tenant = await create_tenant(admin_pool, name, suffixes=("a",))
    token = await login_tenant_member(
        call, admin_pool, password_hash, tenant, email=email
    )
    return tenant, token


async def create_agent(call: Any, token: str, workspace_id: str, name: str = "Support") -> Any:
    return await call(
        "POST", WS_PATH.format(workspace_id), headers=auth(token), json={"name": name}
    )


async def patch_agent(call: Any, token: str, agent_id: str, body: dict[str, Any]) -> Any:
    return await call("PATCH", AGENT_PATH.format(agent_id), headers=auth(token), json=body)


async def create_version(call: Any, token: str, agent_id: str) -> Any:
    return await call("POST", f"{AGENT_PATH.format(agent_id)}/versions", headers=auth(token))


async def test_create_agent_with_default_draft(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, token = await setup_tenant(db_call, admin_pool, password_hash)

    response = await create_agent(db_call, token, tenant["workspace_ids"][0])

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["name"] == "Support"
    assert data["status"] == "active"
    assert data["activeVersionId"] is None
    assert data["draftSnapshot"]["autonomy"] == "A0"
    assert data["draftSnapshot"]["schema_version"] == 1


async def test_duplicate_agent_name_is_conflict(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, token = await setup_tenant(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]

    first = await create_agent(db_call, token, workspace_id)
    second = await create_agent(db_call, token, workspace_id)

    assert first.status_code == 201
    assert second.status_code == 409


async def test_version_requires_instructions(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, token = await setup_tenant(db_call, admin_pool, password_hash)
    created = await create_agent(db_call, token, tenant["workspace_ids"][0])
    agent_id = created.json()["data"]["id"]

    response = await create_version(db_call, token, agent_id)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PARAM_INVALID"


async def test_invalid_draft_is_rejected(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, token = await setup_tenant(db_call, admin_pool, password_hash)
    created = await create_agent(db_call, token, tenant["workspace_ids"][0])
    agent_id = created.json()["data"]["id"]

    response = await patch_agent(db_call, token, agent_id, {"autonomy": "A9"})

    assert response.status_code == 400
    stored = await fetch_one(admin_pool, "SELECT draft_snapshot FROM agent.agents")
    assert stored is not None
    assert stored["draft_snapshot"]["autonomy"] == "A0"


async def test_version_snapshot_is_immutable(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, token = await setup_tenant(db_call, admin_pool, password_hash)
    created = await create_agent(db_call, token, tenant["workspace_ids"][0])
    agent_id = created.json()["data"]["id"]
    await patch_agent(db_call, token, agent_id, {"instructions": "版本一"})

    version = await create_version(db_call, token, agent_id)
    assert version.status_code == 201
    version_data = version.json()["data"]
    assert version_data["versionNo"] == 1
    assert version_data["checksum"].startswith("sha256:")

    await patch_agent(db_call, token, agent_id, {"instructions": "版本二"})

    versions = await db_call(
        "GET", f"{AGENT_PATH.format(agent_id)}/versions", headers=auth(token)
    )
    assert versions.json()["data"][0]["snapshot"]["instructions"] == "版本一"
    assert versions.json()["data"][0]["checksum"] == version_data["checksum"]

    with pytest.raises(psycopg.Error, match="immutable"):
        await execute(
            admin_pool,
            "UPDATE agent.agent_versions SET checksum = 'tampered'",
        )


async def test_publish_and_rollback_switch_active_version(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, token = await setup_tenant(db_call, admin_pool, password_hash)
    created = await create_agent(db_call, token, tenant["workspace_ids"][0])
    agent_id = created.json()["data"]["id"]
    await patch_agent(db_call, token, agent_id, {"instructions": "版本一"})
    first = (await create_version(db_call, token, agent_id)).json()["data"]

    published = await db_call(
        "POST",
        f"{AGENT_PATH.format(agent_id)}/publish",
        headers=auth(token),
        json={"version_id": first["id"]},
    )
    assert published.status_code == 200
    assert published.json()["data"]["agent"]["activeVersionId"] == first["id"]

    await patch_agent(db_call, token, agent_id, {"instructions": "版本二"})
    second = (await create_version(db_call, token, agent_id)).json()["data"]
    await db_call(
        "POST",
        f"{AGENT_PATH.format(agent_id)}/publish",
        headers=auth(token),
        json={"version_id": second["id"]},
    )

    rolled_back = await db_call(
        "POST",
        f"{AGENT_PATH.format(agent_id)}/rollback",
        headers=auth(token),
        json={"version_id": first["id"]},
    )

    assert rolled_back.status_code == 200
    assert rolled_back.json()["data"]["agent"]["activeVersionId"] == first["id"]

    versions = (
        await db_call("GET", f"{AGENT_PATH.format(agent_id)}/versions", headers=auth(token))
    ).json()["data"]
    assert [(item["versionNo"], item["active"]) for item in versions] == [
        (1, True),
        (2, False),
    ]
    assert [item["snapshot"]["instructions"] for item in versions] == ["版本一", "版本二"]
    assert [item["checksum"] for item in versions] == [first["checksum"], second["checksum"]]

    audit = await fetch_all(
        admin_pool,
        "SELECT action FROM audit.audit_logs WHERE action LIKE 'agent.%%' ORDER BY id",
    )
    assert [row["action"] for row in audit].count("agent.publish") == 2
    assert [row["action"] for row in audit].count("agent.rollback") == 1


async def test_publish_foreign_version_is_rejected(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, token = await setup_tenant(db_call, admin_pool, password_hash)
    workspace_id = tenant["workspace_ids"][0]
    first_agent = (await create_agent(db_call, token, workspace_id, "One")).json()["data"]
    second_agent = (await create_agent(db_call, token, workspace_id, "Two")).json()["data"]
    await patch_agent(db_call, token, second_agent["id"], {"instructions": "x"})
    foreign = (await create_version(db_call, token, second_agent["id"])).json()["data"]

    response = await db_call(
        "POST",
        f"{AGENT_PATH.format(first_agent['id'])}/publish",
        headers=auth(token),
        json={"version_id": foreign["id"]},
    )

    assert response.status_code == 400


async def test_archived_agent_cannot_version_or_publish(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, token = await setup_tenant(db_call, admin_pool, password_hash)
    created = await create_agent(db_call, token, tenant["workspace_ids"][0])
    agent_id = created.json()["data"]["id"]
    await patch_agent(db_call, token, agent_id, {"instructions": "x"})
    version = (await create_version(db_call, token, agent_id)).json()["data"]
    await patch_agent(db_call, token, agent_id, {"status": "archived"})

    assert (await create_version(db_call, token, agent_id)).status_code == 409
    publish = await db_call(
        "POST",
        f"{AGENT_PATH.format(agent_id)}/publish",
        headers=auth(token),
        json={"version_id": version["id"]},
    )
    assert publish.status_code == 409


async def test_agent_role_cannot_manage(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, admin_token = await setup_tenant(db_call, admin_pool, password_hash)
    agent = (await create_agent(db_call, admin_token, tenant["workspace_ids"][0])).json()["data"]
    agent_token = await login_tenant_member(
        db_call,
        admin_pool,
        password_hash,
        tenant,
        email="agent-reader@test.local",
        role="agent",
    )

    readable = await db_call("GET", AGENT_PATH.format(agent["id"]), headers=auth(agent_token))
    managed = await create_version(db_call, agent_token, agent["id"])

    assert readable.status_code == 200
    assert managed.status_code == 403
    denied = await fetch_all(
        admin_pool, "SELECT decision FROM audit.audit_logs WHERE action = 'authorize'"
    )
    assert denied == [{"decision": "deny"}]


async def test_cross_tenant_agent_is_not_found(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    owner, owner_token = await setup_tenant(
        db_call, admin_pool, password_hash, name="Owner", email="owner@test.local"
    )
    other, other_token = await setup_tenant(
        db_call, admin_pool, password_hash, name="Other", email="other@test.local"
    )
    agent = (await create_agent(db_call, owner_token, owner["workspace_ids"][0])).json()["data"]

    response = await db_call("GET", AGENT_PATH.format(agent["id"]), headers=auth(other_token))

    assert response.status_code == 404


async def seed_kb_version_id(
    admin_pool: AsyncConnectionPool, tenant: dict[str, Any]
) -> str:
    kb_id = await insert_returning(
        admin_pool,
        "INSERT INTO knowledge.knowledge_bases (tenant_id, workspace_id, name) "
        "VALUES (%s, %s, %s) RETURNING id",
        [tenant["tenant_id"], tenant["workspace_ids"][0], f"KB-{uuid4()}"],
    )
    document_id = await insert_returning(
        admin_pool,
        "INSERT INTO knowledge.documents "
        "(tenant_id, workspace_id, knowledge_base_id, name, source_type) "
        "VALUES (%s, %s, %s, 'd.txt', 'file') RETURNING id",
        [tenant["tenant_id"], tenant["workspace_ids"][0], kb_id],
    )
    version_id = await insert_returning(
        admin_pool,
        "INSERT INTO knowledge.document_versions "
        "(document_id, tenant_id, workspace_id, knowledge_base_id, version_no, "
        " checksum, storage_key, parser, status) "
        "VALUES (%s, %s, %s, %s, 1, 'sha256:x', 'k', 'text', 'ready') RETURNING id",
        [document_id, tenant["tenant_id"], tenant["workspace_ids"][0], kb_id],
    )
    snapshot = {
        "documents": [{"documentId": str(document_id), "versionId": str(version_id),
                       "versionNo": 1, "checksum": "sha256:x"}]
    }
    return str(
        await insert_returning(
            admin_pool,
            "INSERT INTO knowledge.knowledge_base_versions "
            "(knowledge_base_id, tenant_id, workspace_id, version_no, snapshot_json) "
            "VALUES (%s, %s, %s, 1, %s::jsonb) RETURNING id",
            [
                kb_id,
                tenant["tenant_id"],
                tenant["workspace_ids"][0],
                json.dumps(snapshot),
            ],
        )
    )


async def test_version_binding_to_published_knowledge(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, token = await setup_tenant(db_call, admin_pool, password_hash)
    agent = (await create_agent(db_call, token, tenant["workspace_ids"][0])).json()["data"]
    kb_version_id = await seed_kb_version_id(admin_pool, tenant)
    await patch_agent(
        db_call, token, agent["id"],
        {"instructions": "x", "knowledge_base_version_id": kb_version_id},
    )

    response = await create_version(db_call, token, agent["id"])

    assert response.status_code == 201
    assert response.json()["data"]["snapshot"]["knowledge_base_version_id"] == kb_version_id


async def test_version_rejects_unknown_knowledge_version(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant, token = await setup_tenant(db_call, admin_pool, password_hash)
    agent = (await create_agent(db_call, token, tenant["workspace_ids"][0])).json()["data"]
    await patch_agent(
        db_call, token, agent["id"],
        {"instructions": "x", "knowledge_base_version_id": str(uuid4())},
    )

    response = await create_version(db_call, token, agent["id"])

    assert response.status_code == 400


async def test_version_rejects_foreign_knowledge_version(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    owner, _ = await setup_tenant(
        db_call, admin_pool, password_hash, name="KB Owner", email="kb-owner@test.local"
    )
    tenant, token = await setup_tenant(
        db_call, admin_pool, password_hash, name="KB Other", email="kb-other@test.local"
    )
    foreign_kb_version = await seed_kb_version_id(admin_pool, owner)
    agent = (await create_agent(db_call, token, tenant["workspace_ids"][0])).json()["data"]
    await patch_agent(
        db_call, token, agent["id"],
        {"instructions": "x", "knowledge_base_version_id": foreign_kb_version},
    )

    response = await create_version(db_call, token, agent["id"])

    assert response.status_code == 400
