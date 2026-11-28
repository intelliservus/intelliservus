from __future__ import annotations

import io
from typing import Any

import httpx
import pytest
from docx import Document
from psycopg_pool import AsyncConnectionPool
from reportlab.pdfgen import canvas

from saas_api.common.config import Settings
from saas_api.common.errors import AppError
from saas_api.common.logging import JsonLogger
from saas_api.modules.auth.principal import AuthenticatedUser
from saas_api.modules.knowledge.embedding import HashEmbeddingClient
from saas_api.modules.knowledge.service import KnowledgeService
from saas_api.modules.support_adapter.repositories import OutboxEvent
from support import InMemoryObjectStore, create_tenant, fetch_all, fetch_one

PUBLIC_IP = "93.184.216.34"


def make_pdf(text: str) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 720, text)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_docx(text: str) -> bytes:
    document = Document()
    document.add_heading("FAQ", level=1)
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def principal_of(tenant: dict[str, Any], *, user_id: str | None = None) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=user_id or "00000000-0000-0000-0000-000000000001",
        scope="tenant",
        tenant_id=tenant["tenant_id"],
        permissions=["knowledge:read", "knowledge:manage"],
        jti="test",
    )


def build_service(
    pool: AsyncConnectionPool,
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[KnowledgeService, InMemoryObjectStore]:
    store = InMemoryObjectStore()
    service = KnowledgeService(
        pool,
        settings,
        JsonLogger("test", io.StringIO()),
        object_store=store,
        embedding_client=HashEmbeddingClient(settings.embedding_dimensions),
        url_transport=transport,
        parser_isolated=False,
    )
    return service, store


def ingest_event(job_id: str, tenant: dict[str, Any]) -> OutboxEvent:
    return OutboxEvent(
        id="event-" + job_id,
        event_type="knowledge.ingest",
        schema_version=1,
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        trace_id="trace-ingest",
        attempt=1,
        retry_of=None,
        payload={"job_id": job_id},
    )


async def import_file(
    service: KnowledgeService,
    tenant: dict[str, Any],
    kb_id: str,
    *,
    filename: str,
    content: bytes,
) -> dict[str, Any]:
    result = await service.ingest_file(
        principal_of(tenant), kb_id, filename=filename, content=content
    )
    outcome = await service.handle_ingest(ingest_event(result["jobId"], tenant))
    assert outcome == "succeeded"
    return result


async def test_ac_kb_01_imports_five_sources(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "saas_api.modules.knowledge.urls.socket.getaddrinfo",
        lambda host, port: [(2, 1, 6, "", (PUBLIC_IP, port))],
    )

    def url_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=f"<html><body><h1>FAQ</h1><p>{request.url.path}</p></body></html>".encode(),
            headers={"content-type": "text/html"},
        )

    tenant = await create_tenant(admin_pool, "KB Tenant", suffixes=("a",))
    service, _ = build_service(app_pool, settings, transport=httpx.MockTransport(url_handler))
    kb = await service.create_kb(principal_of(tenant), tenant["workspace_ids"][0], "知识库")

    samples = {
        "pdf": [make_pdf(f"订单 {index}") for index in range(3)],
        "docx": [make_docx(f"退款 {index}") for index in range(3)],
        "md": [f"# 指南 {index}\n内容".encode() for index in range(3)],
        "txt": [f"纯文本 {index}".encode() for index in range(3)],
    }
    extensions = {"pdf": "pdf", "docx": "docx", "md": "md", "txt": "txt"}
    for kind, payloads in samples.items():
        for index, payload in enumerate(payloads):
            await import_file(
                service,
                tenant,
                kb["id"],
                filename=f"doc-{kind}-{index}.{extensions[kind]}",
                content=payload,
            )

    for index in range(3):
        result = await service.ingest_url(
            principal_of(tenant),
            kb["id"],
            url=f"http://example.com/page-{index}.html",
            name=None,
        )
        assert await service.handle_ingest(ingest_event(result["jobId"], tenant)) == "succeeded"

    documents = await service.list_documents(principal_of(tenant), kb["id"])
    assert len(documents) == 15
    assert {document["sourceType"] for document in documents} == {"file", "url"}

    rows = await fetch_all(
        admin_pool,
        """
        SELECT v.status, v.checksum, v.parser, v.storage_key,
               (SELECT count(*) FROM knowledge.chunks c
                 WHERE c.document_version_id = v.id) AS chunks
          FROM knowledge.document_versions v
        """,
    )
    assert len(rows) == 15
    assert all(row["status"] == "ready" for row in rows)
    assert all(int(row["chunks"]) >= 1 for row in rows)
    assert all(row["storage_key"] for row in rows)

    published = await service.publish(principal_of(tenant), kb["id"], None)
    assert published["versionNo"] == 1
    assert len(published["snapshot"]["documents"]) == 15


async def test_new_upload_creates_new_version_and_keeps_old_chunks(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Version Tenant", suffixes=("a",))
    service, _ = build_service(app_pool, settings)
    kb = await service.create_kb(principal_of(tenant), tenant["workspace_ids"][0], "KB")
    content = b"# Policy\n\nRefund within 7 days."

    first = await import_file(
        service, tenant, kb["id"], filename="policy.md", content=content
    )
    second = await import_file(
        service, tenant, kb["id"], filename="policy.md", content=content
    )

    versions = await fetch_all(
        admin_pool,
        "SELECT id, version_no, checksum, status FROM knowledge.document_versions "
        "ORDER BY version_no",
    )
    assert [row["version_no"] for row in versions] == [1, 2]
    assert versions[0]["checksum"] == versions[1]["checksum"]
    assert all(row["status"] == "ready" for row in versions)

    first_chunks = await fetch_one(
        admin_pool,
        "SELECT count(*) AS total FROM knowledge.chunks WHERE document_version_id = %s",
        [versions[0]["id"]],
    )
    assert first_chunks == {"total": 1}
    assert second["document"]["id"] == first["document"]["id"]


async def test_publish_snapshot_is_immutable(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Immutable Tenant", suffixes=("a",))
    service, _ = build_service(app_pool, settings)
    kb = await service.create_kb(principal_of(tenant), tenant["workspace_ids"][0], "KB")
    await import_file(
        service, tenant, kb["id"], filename="a.txt", content=b"first"
    )

    first = await service.publish(principal_of(tenant), kb["id"], None)
    second = await service.publish(principal_of(tenant), kb["id"], None)

    assert first["versionNo"] == 1
    assert second["versionNo"] == 2
    stored = await fetch_one(
        admin_pool,
        "SELECT snapshot_json FROM knowledge.knowledge_base_versions WHERE version_no = 1",
    )
    assert stored is not None
    assert stored["snapshot_json"] == first["snapshot"]

    import psycopg

    with pytest.raises(psycopg.Error):
        await fetch_one(
            admin_pool,
            "UPDATE knowledge.knowledge_base_versions SET version_no = 99 "
            "WHERE version_no = 1",
            None,
        )


async def test_publish_rejects_unready_or_foreign_versions(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Publish Guard", suffixes=("a",))
    service, _ = build_service(app_pool, settings)
    kb = await service.create_kb(principal_of(tenant), tenant["workspace_ids"][0], "KB")
    await import_file(service, tenant, kb["id"], filename="a.txt", content=b"hello")

    with pytest.raises(AppError):
        await service.publish(
            principal_of(tenant),
            kb["id"],
            ["00000000-0000-0000-0000-0000000000ff"],
        )


async def test_cross_tenant_knowledge_base_is_not_found(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    owner = await create_tenant(admin_pool, "Owner KB", suffixes=("a",))
    other = await create_tenant(admin_pool, "Other KB", suffixes=("a",))
    service, _ = build_service(app_pool, settings)
    kb = await service.create_kb(principal_of(owner), owner["workspace_ids"][0], "KB")

    with pytest.raises(AppError) as exc:
        await service.list_documents(principal_of(other), kb["id"])
    assert exc.value.status == 404
