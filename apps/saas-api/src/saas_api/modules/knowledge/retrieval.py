from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.logging import JsonLogger
from ...database.transaction import retrieval_context
from ..model_gateway.gateway import ModelGateway
from ..model_gateway.usage import UsageContext
from .embedding import EmbeddingClient
from .repositories import KnowledgeBaseVersionsRepository

VECTOR_CANDIDATES = 40
KEYWORD_CANDIDATES = 40
RRF_K = 60
DEFAULT_TOP_K = 8
SIMILARITY_THRESHOLD = 0.35
SNIPPET_LIMIT = 500


@dataclass(frozen=True)
class Citation:
    index: int
    chunk_id: str
    document_version_id: str
    heading_path: str | None
    page_no: int | None
    snippet: str
    score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "chunkId": self.chunk_id,
            "documentVersionId": self.document_version_id,
            "headingPath": self.heading_path,
            "pageNo": self.page_no,
            "snippet": self.snippet,
            "score": self.score,
        }


@dataclass(frozen=True)
class RetrievalResult:
    citations: list[Citation]
    empty: bool
    meta: dict[str, Any]


class RetrievalService:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        *,
        embedding_client: EmbeddingClient | None = None,
        gateway: ModelGateway | None = None,
        vector_candidates: int = VECTOR_CANDIDATES,
        keyword_candidates: int = KEYWORD_CANDIDATES,
        threshold: float = SIMILARITY_THRESHOLD,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._embedding = embedding_client
        self._gateway = gateway
        self._vector_candidates = vector_candidates
        self._keyword_candidates = keyword_candidates
        self._threshold = threshold

    async def retrieve(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        knowledge_base_version_id: str,
        query: str,
        top_k: int = DEFAULT_TOP_K,
    ) -> RetrievalResult:
        started = time.perf_counter()
        empty_meta = {
            "query": query,
            "topK": top_k,
            "knowledgeBaseVersionId": knowledge_base_version_id,
            "vectorCandidates": 0,
            "keywordCandidates": 0,
            "threshold": self._threshold,
            "empty": True,
            "elapsedMs": 0.0,
        }

        async with retrieval_context(self._pool, tenant_id) as conn:
            version = await KnowledgeBaseVersionsRepository(conn).find_snapshot(
                knowledge_base_version_id
            )
        if version is None or version["workspaceId"] != workspace_id:
            return RetrievalResult([], True, empty_meta)
        version_ids = [
            str(item["versionId"])
            for item in version["snapshot"].get("documents", [])
            if item.get("versionId")
        ]
        if not version_ids:
            return RetrievalResult([], True, empty_meta)

        vector = await self._query_vector(query, tenant_id=tenant_id, workspace_id=workspace_id)
        vector_literal = "[" + ",".join(f"{value:.6f}" for value in vector) + "]"

        async with retrieval_context(self._pool, tenant_id) as conn:
            # 顶层 top-k 向量检索：禁用排序让优化器选择 HNSW 索引，而不是 btree + sort。
            await conn.execute("SET LOCAL enable_sort = off")
            vector_rows = await _vector_search(
                conn, vector_literal, tenant_id, workspace_id, version_ids,
                self._vector_candidates,
            )
            await conn.execute("SET LOCAL enable_sort = on")
            keyword_rows = await _keyword_search(
                conn, query, tenant_id, workspace_id, version_ids,
                self._keyword_candidates,
            )

        fused = _rrf(vector_rows, keyword_rows)
        best_vector = max((row["similarity"] for row in vector_rows), default=0.0)
        is_empty = best_vector < self._threshold and not keyword_rows

        citations = []
        if not is_empty:
            for index, (chunk_id, score) in enumerate(fused[:top_k], start=1):
                row = fused.rows[chunk_id]
                citations.append(
                    Citation(
                        index=index,
                        chunk_id=chunk_id,
                        document_version_id=str(row["document_version_id"]),
                        heading_path=row["heading_path"],
                        page_no=row["page_no"],
                        snippet=str(row["content"])[:SNIPPET_LIMIT],
                        score=round(score, 6),
                    )
                )

        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        meta = {
            **empty_meta,
            "vectorCandidates": len(vector_rows),
            "keywordCandidates": len(keyword_rows),
            "bestVectorSimilarity": round(best_vector, 6),
            "empty": is_empty,
            "elapsedMs": elapsed_ms,
        }
        return RetrievalResult(citations, is_empty, meta)

    async def _query_vector(
        self, query: str, *, tenant_id: str, workspace_id: str
    ) -> list[float]:
        if self._embedding is not None:
            return (await self._embedding.embed([query]))[0]
        result = await self._gateway_for().embed(
            [query], UsageContext(tenant_id=tenant_id, workspace_id=workspace_id)
        )
        return result.vectors[0]

    def _gateway_for(self) -> ModelGateway:
        if self._gateway is None:
            self._gateway = ModelGateway(self._pool, self._settings, JsonLogger("knowledge"))
        return self._gateway


class _Fused:
    def __init__(self) -> None:
        self.scores: dict[str, float] = {}
        self.rows: dict[str, dict[str, Any]] = {}

    def add(self, rows: list[dict[str, Any]]) -> None:
        for rank, row in enumerate(rows, start=1):
            chunk_id = str(row["id"])
            self.rows.setdefault(chunk_id, row)
            self.scores[chunk_id] = self.scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)

    def __getitem__(self, key: slice) -> list[tuple[str, float]]:
        ordered = sorted(self.scores.items(), key=lambda item: item[1], reverse=True)
        return ordered[key]

    def __len__(self) -> int:
        return len(self.scores)


def _rrf(
    vector_rows: list[dict[str, Any]], keyword_rows: list[dict[str, Any]]
) -> _Fused:
    fused = _Fused()
    fused.add(vector_rows)
    fused.add(keyword_rows)
    return fused


async def _vector_search(
    conn: Any,
    vector_literal: str,
    tenant_id: str,
    workspace_id: str,
    version_ids: list[str],
    limit: int,
) -> list[dict[str, Any]]:
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            """
            SELECT id, document_version_id, content, heading_path, page_no,
                   1 - (embedding <=> %s::vector) AS similarity
              FROM knowledge.chunks
             WHERE tenant_id = %s AND workspace_id = %s
               AND document_version_id = ANY(%s::uuid[])
             ORDER BY embedding <=> %s::vector
             LIMIT %s
            """,
            [vector_literal, tenant_id, workspace_id, version_ids, vector_literal, limit],
        )
        return list(await cur.fetchall())


async def _keyword_search(
    conn: Any,
    query: str,
    tenant_id: str,
    workspace_id: str,
    version_ids: list[str],
    limit: int,
) -> list[dict[str, Any]]:
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            """
            SELECT id, document_version_id, content, heading_path, page_no,
                   similarity(content, %s) AS similarity
              FROM knowledge.chunks
             WHERE tenant_id = %s AND workspace_id = %s
               AND document_version_id = ANY(%s::uuid[])
               AND content %% %s
             ORDER BY similarity(content, %s) DESC
             LIMIT %s
            """,
            [query, tenant_id, workspace_id, version_ids, query, query, limit],
        )
        return list(await cur.fetchall())
