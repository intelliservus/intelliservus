from __future__ import annotations

import io
from typing import Any

import pytest
from psycopg_pool import AsyncConnectionPool

from saas_api.common.errors import AppError
from saas_api.common.logging import JsonLogger
from saas_api.modules.auth.principal import AuthenticatedUser
from saas_api.modules.knowledge.embedding import HashEmbeddingClient
from saas_api.modules.knowledge.service import KnowledgeService
from support import (
    InMemoryObjectStore,
    auth,
    create_tenant,
    login_tenant_member,
)


@pytest.fixture
def fake_object_store(monkeypatch: pytest.MonkeyPatch) -> None:
    from saas_api.modules.knowledge import service as service_module

    class _Store(InMemoryObjectStore):
        def __init__(self, **_: Any) -> None:
            super().__init__()

    monkeypatch.setattr(service_module, "S3ObjectStore", _Store)


WS_PATH = "/api/v1/workspaces/{}/knowledge-bases"
KB_PATH = "/api/v1/kb/{}/documents"


async def admin_token(
    call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    tenant: dict[str, Any],
    email: str,
) -> str:
    return await login_tenant_member(call, admin_pool, password_hash, tenant, email=email)


async def test_create_and_list_knowledge_bases(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "KB API", suffixes=("a",))
    token = await admin_token(db_call, admin_pool, password_hash, tenant, "kb@test.local")
    workspace_id = tenant["workspace_ids"][0]

    created = await db_call(
        "POST", WS_PATH.format(workspace_id), headers=auth(token), json={"name": "政策库"}
    )
    listed = await db_call("GET", WS_PATH.format(workspace_id), headers=auth(token))

    assert created.status_code == 201
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()["data"]] == ["政策库"]


async def test_agent_cannot_manage_knowledge(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "KB Agent", suffixes=("a",))
    token = await login_tenant_member(
        db_call, admin_pool, password_hash, tenant, email="kb-agent@test.local", role="agent"
    )

    response = await db_call(
        "POST",
        WS_PATH.format(tenant["workspace_ids"][0]),
        headers=auth(token),
        json={"name": "nope"},
    )

    assert response.status_code == 403


async def test_upload_file_via_api(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
    fake_object_store: None,
) -> None:
    tenant = await create_tenant(admin_pool, "KB Upload", suffixes=("a",))
    token = await admin_token(db_call, admin_pool, password_hash, tenant, "upload@test.local")
    workspace_id = tenant["workspace_ids"][0]
    kb = await db_call(
        "POST", WS_PATH.format(workspace_id), headers=auth(token), json={"name": "KB"}
    )
    kb_id = kb.json()["data"]["id"]

    response = await db_call(
        "POST",
        KB_PATH.format(kb_id),
        headers=auth(token),
        files={"file": ("faq.md", b"# FAQ\n\nRefund policy", "text/markdown")},
    )

    assert response.status_code == 201
    assert response.json()["data"]["document"]["sourceType"] == "file"


async def test_upload_rejects_fake_pdf(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "KB Fake", suffixes=("a",))
    token = await admin_token(db_call, admin_pool, password_hash, tenant, "fake@test.local")
    kb = await db_call(
        "POST",
        WS_PATH.format(tenant["workspace_ids"][0]),
        headers=auth(token),
        json={"name": "KB"},
    )
    kb_id = kb.json()["data"]["id"]

    response = await db_call(
        "POST",
        KB_PATH.format(kb_id),
        headers=auth(token),
        files={"file": ("doc.pdf", b"not a pdf", "application/pdf")},
    )

    assert response.status_code == 400


async def test_cross_tenant_knowledge_base_is_hidden(
    db_call: Any,
    admin_pool: AsyncConnectionPool,
    password_hash: str,
    clean_db: None,
) -> None:
    owner = await create_tenant(admin_pool, "KB Owner", suffixes=("a",))
    other = await create_tenant(admin_pool, "KB Other", suffixes=("a",))
    owner_token = await admin_token(
        db_call, admin_pool, password_hash, owner, "owner-kb@test.local"
    )
    other_token = await admin_token(
        db_call, admin_pool, password_hash, other, "other-kb@test.local"
    )
    kb = await db_call(
        "POST",
        WS_PATH.format(owner["workspace_ids"][0]),
        headers=auth(owner_token),
        json={"name": "KB"},
    )
    kb_id = kb.json()["data"]["id"]

    response = await db_call(
        "GET", KB_PATH.format(kb_id), headers=auth(other_token)
    )

    assert response.status_code == 404


async def test_document_quota_is_enforced(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Any,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "KB Quota", suffixes=("a",))
    service = KnowledgeService(
        app_pool,
        settings.model_copy(update={"ingest_max_documents_per_kb": 1}),
        JsonLogger("test", io.StringIO()),
        object_store=InMemoryObjectStore(),
        embedding_client=HashEmbeddingClient(8),
        parser_isolated=False,
    )
    principal = AuthenticatedUser(
        user_id="00000000-0000-0000-0000-000000000009",
        scope="tenant",
        tenant_id=tenant["tenant_id"],
        permissions=["knowledge:manage"],
        jti="t",
    )
    kb = await service.create_kb(principal, tenant["workspace_ids"][0], "KB")
    await service.ingest_file(
        principal, kb["id"], filename="a.txt", content=b"first"
    )

    with pytest.raises(AppError) as exc:
        await service.ingest_file(
            principal, kb["id"], filename="b.txt", content=b"second"
        )
    assert exc.value.status == 429
