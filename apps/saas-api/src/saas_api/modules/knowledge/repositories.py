from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ...database.repository import Repository


@dataclass(frozen=True)
class KnowledgeBaseRecord:
    id: str
    tenant_id: str
    workspace_id: str
    name: str
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workspaceId": self.workspace_id,
            "name": self.name,
            "status": self.status,
        }


@dataclass(frozen=True)
class DocumentRecord:
    id: str
    tenant_id: str
    workspace_id: str
    knowledge_base_id: str
    name: str
    source_type: str
    source_uri: str | None
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "knowledgeBaseId": self.knowledge_base_id,
            "name": self.name,
            "sourceType": self.source_type,
            "sourceUri": self.source_uri,
            "status": self.status,
        }


@dataclass(frozen=True)
class DocumentVersionRecord:
    id: str
    document_id: str
    tenant_id: str
    workspace_id: str
    knowledge_base_id: str
    version_no: int
    checksum: str
    storage_key: str
    source_uri: str | None
    parser: str | None
    status: str
    created_by: str | None
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "documentId": self.document_id,
            "versionNo": self.version_no,
            "checksum": self.checksum,
            "storageKey": self.storage_key,
            "sourceUri": self.source_uri,
            "parser": self.parser,
            "status": self.status,
            "createdBy": self.created_by,
            "createdAt": self.created_at.isoformat(),
        }


@dataclass(frozen=True)
class IngestionJobRecord:
    id: str
    tenant_id: str
    workspace_id: str
    knowledge_base_id: str
    document_id: str | None
    source_type: str
    source_ref: str | None
    storage_key: str | None
    stage: str
    progress: int
    status: str
    attempts: int
    last_error: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "knowledgeBaseId": self.knowledge_base_id,
            "documentId": self.document_id,
            "sourceType": self.source_type,
            "stage": self.stage,
            "progress": self.progress,
            "status": self.status,
            "attempts": self.attempts,
            "lastError": self.last_error,
        }


class KnowledgeBasesRepository(Repository):
    async def create(
        self, *, tenant_id: str, workspace_id: str, name: str, created_by: str | None
    ) -> KnowledgeBaseRecord:
        kb_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO knowledge.knowledge_bases
                  (id, tenant_id, workspace_id, name, created_by)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, tenant_id, workspace_id, name, status
                """,
                [kb_id, tenant_id, workspace_id, name, created_by],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("knowledge base insert returned no row")
        return _kb(row)

    async def find_by_id(self, kb_id: str) -> KnowledgeBaseRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "SELECT id, tenant_id, workspace_id, name, status "
                "FROM knowledge.knowledge_bases WHERE id = %s",
                [kb_id],
            )
            row = await cur.fetchone()
        return None if row is None else _kb(row)

    async def find_by_name(
        self, workspace_id: str, name: str
    ) -> KnowledgeBaseRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "SELECT id, tenant_id, workspace_id, name, status "
                "FROM knowledge.knowledge_bases WHERE workspace_id = %s AND name = %s",
                [workspace_id, name],
            )
            row = await cur.fetchone()
        return None if row is None else _kb(row)

    async def list_for_workspace(self, workspace_id: str) -> list[KnowledgeBaseRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "SELECT id, tenant_id, workspace_id, name, status "
                "FROM knowledge.knowledge_bases WHERE workspace_id = %s ORDER BY name",
                [workspace_id],
            )
            rows = await cur.fetchall()
        return [_kb(row) for row in rows]


class DocumentsRepository(Repository):
    async def create(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        knowledge_base_id: str,
        name: str,
        source_type: str,
        source_uri: str | None,
        created_by: str | None,
    ) -> DocumentRecord:
        document_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO knowledge.documents
                  (id, tenant_id, workspace_id, knowledge_base_id, name,
                   source_type, source_uri, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, tenant_id, workspace_id, knowledge_base_id, name,
                          source_type, source_uri, status
                """,
                [
                    document_id,
                    tenant_id,
                    workspace_id,
                    knowledge_base_id,
                    name,
                    source_type,
                    source_uri,
                    created_by,
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("document insert returned no row")
        return _document(row)

    async def find_by_id(self, document_id: str) -> DocumentRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, knowledge_base_id, name,
                       source_type, source_uri, status
                  FROM knowledge.documents WHERE id = %s
                """,
                [document_id],
            )
            row = await cur.fetchone()
        return None if row is None else _document(row)

    async def find_by_source(
        self, knowledge_base_id: str, source_type: str, source_key: str
    ) -> DocumentRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, knowledge_base_id, name,
                       source_type, source_uri, status
                  FROM knowledge.documents
                 WHERE knowledge_base_id = %s AND source_type = %s
                   AND COALESCE(source_uri, name) = %s
                 ORDER BY created_at LIMIT 1
                """,
                [knowledge_base_id, source_type, source_key],
            )
            row = await cur.fetchone()
        return None if row is None else _document(row)

    async def list_for_kb(self, knowledge_base_id: str) -> list[DocumentRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, knowledge_base_id, name,
                       source_type, source_uri, status
                  FROM knowledge.documents
                 WHERE knowledge_base_id = %s
                 ORDER BY created_at DESC
                """,
                [knowledge_base_id],
            )
            rows = await cur.fetchall()
        return [_document(row) for row in rows]

    async def count_for_kb(self, knowledge_base_id: str) -> int:
        async with self.conn.cursor() as cur:
            await cur.execute(
                "SELECT count(*) FROM knowledge.documents WHERE knowledge_base_id = %s",
                [knowledge_base_id],
            )
            row = await cur.fetchone()
        return 0 if row is None else int(row[0])


class DocumentVersionsRepository(Repository):
    async def next_version_no(self, document_id: str) -> int:
        async with self.conn.cursor() as cur:
            await cur.execute(
                """
                SELECT COALESCE(max(version_no), 0)
                  FROM knowledge.document_versions WHERE document_id = %s
                """,
                [document_id],
            )
            row = await cur.fetchone()
        return 0 if row is None else int(row[0])

    async def create_draft(
        self,
        *,
        document: DocumentRecord,
        version_no: int,
        checksum: str,
        storage_key: str,
        parser: str,
        created_by: str | None,
    ) -> DocumentVersionRecord:
        version_id = str(uuid4())
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                INSERT INTO knowledge.document_versions
                  (id, document_id, tenant_id, workspace_id, knowledge_base_id,
                   version_no, checksum, storage_key, source_uri, parser,
                   status, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'draft', %s)
                RETURNING id, document_id, tenant_id, workspace_id, knowledge_base_id,
                          version_no, checksum, storage_key, source_uri, parser,
                          status, created_by, created_at
                """,
                [
                    version_id,
                    document.id,
                    document.tenant_id,
                    document.workspace_id,
                    document.knowledge_base_id,
                    version_no,
                    checksum,
                    storage_key,
                    document.source_uri,
                    parser,
                    created_by,
                ],
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("document version insert returned no row")
        return _version(row)

    async def latest_draft(self, document_id: str) -> DocumentVersionRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, document_id, tenant_id, workspace_id, knowledge_base_id,
                       version_no, checksum, storage_key, source_uri, parser,
                       status, created_by, created_at
                  FROM knowledge.document_versions
                 WHERE document_id = %s AND status = 'draft'
                 ORDER BY version_no DESC LIMIT 1
                """,
                [document_id],
            )
            row = await cur.fetchone()
        return None if row is None else _version(row)

    async def set_parser(self, version_id: str, parser: str) -> None:
        await self.conn.execute(
            "UPDATE knowledge.document_versions SET parser = %s, updated_at = now() "
            "WHERE id = %s",
            [parser, version_id],
        )

    async def find_by_id(self, version_id: str) -> DocumentVersionRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, document_id, tenant_id, workspace_id, knowledge_base_id,
                       version_no, checksum, storage_key, source_uri, parser,
                       status, created_by, created_at
                  FROM knowledge.document_versions WHERE id = %s
                """,
                [version_id],
            )
            row = await cur.fetchone()
        return None if row is None else _version(row)

    async def list_for_document(self, document_id: str) -> list[DocumentVersionRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, document_id, tenant_id, workspace_id, knowledge_base_id,
                       version_no, checksum, storage_key, source_uri, parser,
                       status, created_by, created_at
                  FROM knowledge.document_versions
                 WHERE document_id = %s
                 ORDER BY version_no
                """,
                [document_id],
            )
            rows = await cur.fetchall()
        return [_version(row) for row in rows]

    async def mark_ready(self, version_id: str) -> None:
        await self.conn.execute(
            "UPDATE knowledge.document_versions SET status = 'ready', updated_at = now() "
            "WHERE id = %s",
            [version_id],
        )

    async def mark_failed(self, version_id: str) -> None:
        await self.conn.execute(
            "UPDATE knowledge.document_versions SET status = 'failed', updated_at = now() "
            "WHERE id = %s",
            [version_id],
        )

    async def ready_versions_for_kb(
        self, knowledge_base_id: str, version_ids: list[str] | None
    ) -> list[DocumentVersionRecord]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            if version_ids is None:
                await cur.execute(
                    """
                    SELECT id, document_id, tenant_id, workspace_id, knowledge_base_id,
                           version_no, checksum, storage_key, source_uri, parser,
                           status, created_by, created_at
                      FROM knowledge.document_versions
                     WHERE knowledge_base_id = %s AND status = 'ready'
                     ORDER BY document_id, version_no
                    """,
                    [knowledge_base_id],
                )
            else:
                await cur.execute(
                    """
                    SELECT id, document_id, tenant_id, workspace_id, knowledge_base_id,
                           version_no, checksum, storage_key, source_uri, parser,
                           status, created_by, created_at
                      FROM knowledge.document_versions
                     WHERE id = ANY(%s::uuid[]) AND status = 'ready'
                     ORDER BY document_id, version_no
                    """,
                    [version_ids],
                )
            rows = await cur.fetchall()
        return [_version(row) for row in rows]


class ChunksRepository(Repository):
    async def replace_all(
        self,
        *,
        document_version: DocumentVersionRecord,
        chunks: list[dict[str, Any]],
    ) -> int:
        async with self.conn.cursor() as cur:
            await cur.execute(
                "DELETE FROM knowledge.chunks WHERE document_version_id = %s",
                [document_version.id],
            )
            for index, chunk in enumerate(chunks):
                await cur.execute(
                    """
                    INSERT INTO knowledge.chunks
                      (tenant_id, workspace_id, knowledge_base_id,
                       document_version_id, chunk_index, content, heading_path,
                       page_no, char_start, char_end, embedding, tsv)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                            %s::vector, to_tsvector('simple', %s))
                    """,
                    [
                        document_version.tenant_id,
                        document_version.workspace_id,
                        document_version.knowledge_base_id,
                        document_version.id,
                        index,
                        chunk["content"],
                        chunk.get("heading_path"),
                        chunk.get("page_no"),
                        chunk.get("char_start"),
                        chunk.get("char_end"),
                        _vector_literal(chunk["embedding"]),
                        chunk["content"],
                    ],
                )
        return len(chunks)

    async def count_for_version(self, version_id: str) -> int:
        async with self.conn.cursor() as cur:
            await cur.execute(
                "SELECT count(*) FROM knowledge.chunks WHERE document_version_id = %s",
                [version_id],
            )
            row = await cur.fetchone()
        return 0 if row is None else int(row[0])


class KnowledgeBaseVersionsRepository(Repository):
    async def find_snapshot(self, version_id: str) -> dict[str, Any] | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, knowledge_base_id, workspace_id, version_no, snapshot_json
                  FROM knowledge.knowledge_base_versions WHERE id = %s
                """,
                [version_id],
            )
            row = await cur.fetchone()
        if row is None:
            return None
        return {
            "id": str(row["id"]),
            "knowledgeBaseId": str(row["knowledge_base_id"]),
            "workspaceId": str(row["workspace_id"]),
            "versionNo": int(row["version_no"]),
            "snapshot": dict(row["snapshot_json"] or {}),
        }

    async def list_for_kb(self, knowledge_base_id: str) -> list[dict[str, Any]]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, knowledge_base_id, workspace_id, version_no,
                       snapshot_json, published_at
                  FROM knowledge.knowledge_base_versions
                 WHERE knowledge_base_id = %s
                 ORDER BY version_no
                """,
                [knowledge_base_id],
            )
            rows = await cur.fetchall()
        return [
            {
                "id": str(row["id"]),
                "knowledgeBaseId": str(row["knowledge_base_id"]),
                "workspaceId": str(row["workspace_id"]),
                "versionNo": int(row["version_no"]),
                "snapshot": dict(row["snapshot_json"] or {}),
                "publishedAt": row["published_at"].isoformat(),
            }
            for row in rows
        ]

    async def publish(
        self,
        *,
        knowledge_base: KnowledgeBaseRecord,
        snapshot: dict[str, Any],
        created_by: str | None,
    ) -> dict[str, Any]:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT COALESCE(max(version_no), 0) AS version_no
                  FROM knowledge.knowledge_base_versions
                 WHERE knowledge_base_id = %s
                """,
                [knowledge_base.id],
            )
            row = await cur.fetchone()
            version_no = (0 if row is None else int(row["version_no"])) + 1
            await cur.execute(
                """
                INSERT INTO knowledge.knowledge_base_versions
                  (knowledge_base_id, tenant_id, workspace_id, version_no,
                   snapshot_json, created_by)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, version_no, published_at
                """,
                [
                    knowledge_base.id,
                    knowledge_base.tenant_id,
                    knowledge_base.workspace_id,
                    version_no,
                    Jsonb(snapshot),
                    created_by,
                ],
            )
            created = await cur.fetchone()
        if created is None:
            raise RuntimeError("knowledge base version insert returned no row")
        return {
            "id": str(created["id"]),
            "knowledgeBaseId": knowledge_base.id,
            "versionNo": int(created["version_no"]),
            "publishedAt": created["published_at"].isoformat(),
            "snapshot": snapshot,
        }


class IngestionJobsRepository(Repository):
    async def create(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        knowledge_base_id: str,
        document_id: str,
        source_type: str,
        source_ref: str | None,
        storage_key: str | None,
    ) -> str:
        job_id = str(uuid4())
        await self.conn.execute(
            """
            INSERT INTO knowledge.ingestion_jobs
              (id, tenant_id, workspace_id, knowledge_base_id, document_id,
               source_type, source_ref, storage_key, stage, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'store', 'queued')
            """,
            [
                job_id,
                tenant_id,
                workspace_id,
                knowledge_base_id,
                document_id,
                source_type,
                source_ref,
                storage_key,
            ],
        )
        return job_id

    async def find_by_id(self, job_id: str) -> IngestionJobRecord | None:
        async with self.conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT id, tenant_id, workspace_id, knowledge_base_id, document_id,
                       source_type, source_ref, storage_key, stage, progress,
                       status, attempts, last_error
                  FROM knowledge.ingestion_jobs WHERE id = %s
                """,
                [job_id],
            )
            row = await cur.fetchone()
        return None if row is None else _job(row)

    async def set_stage(self, job_id: str, stage: str, progress: int) -> None:
        await self.conn.execute(
            """
            UPDATE knowledge.ingestion_jobs
               SET stage = %s, progress = %s, status = 'running',
                   attempts = attempts + 1, updated_at = now()
             WHERE id = %s
            """,
            [stage, progress, job_id],
        )

    async def mark_succeeded(self, job_id: str) -> None:
        await self.conn.execute(
            """
            UPDATE knowledge.ingestion_jobs
               SET status = 'succeeded', progress = 100, last_error = NULL,
                   updated_at = now()
             WHERE id = %s
            """,
            [job_id],
        )

    async def mark_failed(self, job_id: str, error: str) -> None:
        await self.conn.execute(
            """
            UPDATE knowledge.ingestion_jobs
               SET status = 'failed', last_error = %s, updated_at = now()
             WHERE id = %s
            """,
            [error[:500], job_id],
        )


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{value:.6f}" for value in values) + "]"


def _kb(row: dict[str, Any]) -> KnowledgeBaseRecord:
    return KnowledgeBaseRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        name=str(row["name"]),
        status=str(row["status"]),
    )


def _document(row: dict[str, Any]) -> DocumentRecord:
    return DocumentRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        knowledge_base_id=str(row["knowledge_base_id"]),
        name=str(row["name"]),
        source_type=str(row["source_type"]),
        source_uri=None if row["source_uri"] is None else str(row["source_uri"]),
        status=str(row["status"]),
    )


def _version(row: dict[str, Any]) -> DocumentVersionRecord:
    return DocumentVersionRecord(
        id=str(row["id"]),
        document_id=str(row["document_id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        knowledge_base_id=str(row["knowledge_base_id"]),
        version_no=int(row["version_no"]),
        checksum=str(row["checksum"]),
        storage_key=str(row["storage_key"]),
        source_uri=None if row["source_uri"] is None else str(row["source_uri"]),
        parser=None if row["parser"] is None else str(row["parser"]),
        status=str(row["status"]),
        created_by=None if row["created_by"] is None else str(row["created_by"]),
        created_at=row["created_at"],
    )


def _job(row: dict[str, Any]) -> IngestionJobRecord:
    return IngestionJobRecord(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        workspace_id=str(row["workspace_id"]),
        knowledge_base_id=str(row["knowledge_base_id"]),
        document_id=None if row["document_id"] is None else str(row["document_id"]),
        source_type=str(row["source_type"]),
        source_ref=None if row["source_ref"] is None else str(row["source_ref"]),
        storage_key=None if row["storage_key"] is None else str(row["storage_key"]),
        stage=str(row["stage"]),
        progress=int(row["progress"]),
        status=str(row["status"]),
        attempts=int(row["attempts"]),
        last_error=None if row["last_error"] is None else str(row["last_error"]),
    )
