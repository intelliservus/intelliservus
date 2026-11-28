from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from psycopg_pool import AsyncConnectionPool

from saas_api.common.config import Settings
from saas_api.modules.knowledge.embedding import HashEmbeddingClient
from saas_api.modules.knowledge.retrieval import RetrievalService, _rrf
from support import create_tenant, insert_returning


async def seed_kb_version(
    admin_pool: AsyncConnectionPool,
    tenant: dict[str, Any],
    *,
    contents: list[str],
    settings: Settings,
    publish: bool = True,
) -> dict[str, Any]:
    embedding = HashEmbeddingClient(settings.embedding_dimensions)
    vectors = await embedding.embed(contents)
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
        "VALUES (%s, %s, %s, 'doc.txt', 'file') RETURNING id",
        [tenant["tenant_id"], tenant["workspace_ids"][0], kb_id],
    )
    version_id = await insert_returning(
        admin_pool,
        "INSERT INTO knowledge.document_versions "
        "(document_id, tenant_id, workspace_id, knowledge_base_id, version_no, "
        " checksum, storage_key, parser, status) "
        "VALUES (%s, %s, %s, %s, 1, 'sha256:x', 'key', 'text', 'ready') RETURNING id",
        [document_id, tenant["tenant_id"], tenant["workspace_ids"][0], kb_id],
    )
    chunk_ids = []
    for index, (content, vector) in enumerate(zip(contents, vectors, strict=True)):
        literal = "[" + ",".join(f"{value:.6f}" for value in vector) + "]"
        chunk_id = await insert_returning(
            admin_pool,
            """
            INSERT INTO knowledge.chunks
              (tenant_id, workspace_id, knowledge_base_id, document_version_id,
               chunk_index, content, heading_path, page_no, embedding, tsv)
            VALUES (%s, %s, %s, %s, %s, %s, 'Section', 1, %s::vector,
                    to_tsvector('simple', %s))
            RETURNING id
            """,
            [
                tenant["tenant_id"],
                tenant["workspace_ids"][0],
                kb_id,
                version_id,
                index,
                content,
                literal,
                content,
            ],
        )
        chunk_ids.append(str(chunk_id))
    snapshot = {
        "documents": [
            {
                "documentId": str(document_id),
                "versionId": str(version_id),
                "versionNo": 1,
                "checksum": "sha256:x",
            }
        ]
    }
    kb_version_id = await insert_returning(
        admin_pool,
        "INSERT INTO knowledge.knowledge_base_versions "
        "(knowledge_base_id, tenant_id, workspace_id, version_no, snapshot_json) "
        "VALUES (%s, %s, %s, %s, %s::jsonb) RETURNING id",
        [
            kb_id,
            tenant["tenant_id"],
            tenant["workspace_ids"][0],
            1 if publish else 0,
            json.dumps(snapshot),
        ],
    )
    return {
        "kb_id": str(kb_id),
        "version_id": str(version_id),
        "kb_version_id": str(kb_version_id),
        "chunk_ids": chunk_ids,
    }


async def test_retrieval_returns_locatable_citations(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "Retrieval Tenant", suffixes=("a",))
    seeded = await seed_kb_version(
        admin_pool,
        tenant,
        contents=["退款政策：7 天内可退", "配送范围：全国"],
        settings=settings,
    )
    service = RetrievalService(app_pool, settings)

    result = await service.retrieve(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        knowledge_base_version_id=seeded["kb_version_id"],
        query="退款政策：7 天内可退",
    )

    assert result.empty is False
    assert result.citations
    top = result.citations[0]
    assert top.chunk_id == seeded["chunk_ids"][0]
    assert top.document_version_id == seeded["version_id"]
    assert top.heading_path == "Section"
    assert top.page_no == 1
    assert result.meta["vectorCandidates"] >= 1


async def test_retrieval_is_scoped_to_tenant(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    owner = await create_tenant(admin_pool, "Owner Retrieval", suffixes=("a",))
    other = await create_tenant(admin_pool, "Other Retrieval", suffixes=("a",))
    seeded = await seed_kb_version(
        admin_pool, owner, contents=["退款政策"], settings=settings
    )
    service = RetrievalService(app_pool, settings)

    result = await service.retrieve(
        tenant_id=other["tenant_id"],
        workspace_id=other["workspace_ids"][0],
        knowledge_base_version_id=seeded["kb_version_id"],
        query="退款政策",
    )

    assert result.empty is True
    assert result.citations == []


async def test_retrieval_without_evidence_is_empty(
    app_pool: AsyncConnectionPool,
    admin_pool: AsyncConnectionPool,
    settings: Settings,
    password_hash: str,
    clean_db: None,
) -> None:
    tenant = await create_tenant(admin_pool, "No Evidence", suffixes=("a",))
    seeded = await seed_kb_version(
        admin_pool, tenant, contents=["退款政策"], settings=settings
    )
    service = RetrievalService(app_pool, settings)

    result = await service.retrieve(
        tenant_id=tenant["tenant_id"],
        workspace_id=tenant["workspace_ids"][0],
        knowledge_base_version_id=seeded["kb_version_id"],
        query="zzzz-not-related-token-xyz",
        top_k=8,
    )

    assert result.empty is True
    assert result.citations == []
    assert result.meta["empty"] is True


def test_rrf_merges_vector_and_keyword_candidates() -> None:
    vector_rows = [{"id": "a"}, {"id": "b"}]
    keyword_rows = [{"id": "c"}, {"id": "a"}]

    fused = _rrf(vector_rows, keyword_rows)

    ordered = [chunk_id for chunk_id, _ in fused[:]]
    assert set(ordered) == {"a", "b", "c"}
    assert ordered[0] == "a"
