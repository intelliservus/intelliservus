from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..auth.principal import AuthenticatedUser
from ..model_gateway.gateway import ModelGateway
from ..model_gateway.providers import ModelUnavailable
from ..model_gateway.usage import UsageContext
from ..support_adapter.repositories import OutboxEvent, OutboxRepository
from ..support_adapter.service import ProcessingError
from .chunking import chunk_document
from .embedding import EmbeddingClient
from .parsing import IngestError, parse_document, validate_file
from .repositories import (
    ChunksRepository,
    DocumentsRepository,
    DocumentVersionRecord,
    DocumentVersionsRepository,
    IngestionJobRecord,
    IngestionJobsRepository,
    KnowledgeBasesRepository,
    KnowledgeBaseVersionsRepository,
)
from .storage import ObjectStore, ObjectStoreError, S3ObjectStore
from .urls import UrlFetchError, fetch_url

INGEST_EVENT = "knowledge.ingest"

PERMANENT_ERRORS = {
    "unsupported_type",
    "empty_file",
    "file_too_large",
    "archive_too_many_files",
    "archive_too_large",
    "archive_ratio",
    "archive_nested",
    "parse_failed",
    "parse_timeout",
}

CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".html": "text/html",
    ".htm": "text/html",
    ".txt": "text/plain",
}

class KnowledgeService:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        object_store: ObjectStore | None = None,
        embedding_client: EmbeddingClient | None = None,
        gateway: ModelGateway | None = None,
        url_transport: httpx.AsyncBaseTransport | None = None,
        parser_isolated: bool = True,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._store = object_store
        self._bucket_ready = object_store is not None and not hasattr(object_store, "ensure_bucket")
        self._embedding = embedding_client
        self._gateway = gateway
        self._url_transport = url_transport
        self._parser_isolated = parser_isolated

    # --- 知识库 ---------------------------------------------------------------

    async def create_kb(
        self, principal: AuthenticatedUser, workspace_id: str, name: str
    ) -> dict[str, Any]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            repo = KnowledgeBasesRepository(conn)
            if await repo.find_by_name(workspace_id, name) is not None:
                raise AppError(409, "RESOURCE_CONFLICT", "knowledge base name exists")
            kb = await repo.create(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                name=name,
                created_by=principal.user_id,
            )
        return kb.to_dict()

    async def list_kbs(
        self, principal: AuthenticatedUser, workspace_id: str
    ) -> list[dict[str, Any]]:
        tenant_id = await self._tenant_of(principal, workspace_id)
        async with tenant_context(self._pool, tenant_id) as conn:
            kbs = await KnowledgeBasesRepository(conn).list_for_workspace(workspace_id)
        return [kb.to_dict() for kb in kbs]

    # --- 摄取 -----------------------------------------------------------------

    async def ingest_file(
        self,
        principal: AuthenticatedUser,
        kb_id: str,
        *,
        filename: str,
        content: bytes,
    ) -> dict[str, Any]:
        kb = await self._load_kb(principal, kb_id)
        try:
            validate_file(
                content, filename, max_bytes=self._settings.ingest_max_file_bytes
            )
        except IngestError as exc:
            raise AppError(400, "PARAM_INVALID", str(exc), {"reason": exc.code}) from exc
        return await self._ingest_bytes(
            principal,
            kb,
            name=filename,
            filename=filename,
            content=content,
            source_type="file",
            source_uri=None,
        )

    async def ingest_url(
        self,
        principal: AuthenticatedUser,
        kb_id: str,
        *,
        url: str,
        name: str | None,
    ) -> dict[str, Any]:
        kb = await self._load_kb(principal, kb_id)
        try:
            fetched = await fetch_url(
                url,
                max_bytes=self._settings.ingest_url_max_bytes,
                timeout_seconds=self._settings.ingest_url_timeout_seconds,
                robots_check=self._settings.ingest_robots_check,
                transport=self._url_transport,
                pool=self._pool,
                logger=self._logger,
                tenant_id=kb.tenant_id,
                workspace_id=kb.workspace_id,
            )
        except UrlFetchError as exc:
            raise AppError(400, "PARAM_INVALID", str(exc), {"reason": exc.code}) from exc
        filename = _filename_from_url(fetched.url)
        try:
            validate_file(
                fetched.body, filename, max_bytes=self._settings.ingest_max_file_bytes
            )
        except IngestError as exc:
            raise AppError(400, "PARAM_INVALID", str(exc), {"reason": exc.code}) from exc
        return await self._ingest_bytes(
            principal,
            kb,
            name=name or filename,
            filename=filename,
            content=fetched.body,
            source_type="url",
            source_uri=fetched.url,
        )

    async def _ingest_bytes(
        self,
        principal: AuthenticatedUser,
        kb: Any,
        *,
        name: str,
        filename: str,
        content: bytes,
        source_type: str,
        source_uri: str | None,
    ) -> dict[str, Any]:
        store = await self._ensure_store()
        checksum = hashlib.sha256(content).hexdigest()
        async with tenant_context(self._pool, kb.tenant_id) as conn:
            documents = DocumentsRepository(conn)
            if await documents.count_for_kb(kb.id) >= self._settings.ingest_max_documents_per_kb:
                raise AppError(429, "QUOTA_EXCEEDED", "document quota reached")
            source_key = source_uri if source_type == "url" else name
            document = await documents.find_by_source(
                kb.id, source_type, source_key or name
            )
            if document is None:
                document = await documents.create(
                    tenant_id=kb.tenant_id,
                    workspace_id=kb.workspace_id,
                    knowledge_base_id=kb.id,
                    name=name,
                    source_type=source_type,
                    source_uri=source_uri,
                    created_by=principal.user_id,
                )
        storage_key = (
            f"{kb.tenant_id}/{kb.workspace_id}/knowledge/documents/"
            f"{document.id}/{uuid4()}/{filename}"
        )
        try:
            await store.put(
                storage_key,
                content,
                content_type=CONTENT_TYPES.get(_extension(filename), "application/octet-stream"),
            )
        except ObjectStoreError as exc:
            raise AppError(
                503, "SYS_DEPENDENCY_UNAVAILABLE", "object storage unavailable"
            ) from exc

        async with tenant_context(self._pool, kb.tenant_id) as conn:
            versions = DocumentVersionsRepository(conn)
            await versions.create_draft(
                document=document,
                version_no=await versions.next_version_no(document.id) + 1,
                checksum=checksum,
                storage_key=storage_key,
                parser="pending",
                created_by=principal.user_id,
            )
            job_id = await IngestionJobsRepository(conn).create(
                tenant_id=kb.tenant_id,
                workspace_id=kb.workspace_id,
                knowledge_base_id=kb.id,
                document_id=document.id,
                source_type=source_type,
                source_ref=source_uri or filename,
                storage_key=storage_key,
            )
            await OutboxRepository(conn).enqueue(
                event_type=INGEST_EVENT,
                tenant_id=kb.tenant_id,
                workspace_id=kb.workspace_id,
                payload={"job_id": job_id, "checksum": checksum},
                occurred_at=datetime.now(UTC),
                trace_id="",
            )
        return {"document": document.to_dict(), "jobId": job_id}

    async def list_documents(
        self, principal: AuthenticatedUser, kb_id: str
    ) -> list[dict[str, Any]]:
        kb = await self._load_kb(principal, kb_id)
        async with tenant_context(self._pool, kb.tenant_id) as conn:
            documents = await DocumentsRepository(conn).list_for_kb(kb.id)
            versions = DocumentVersionsRepository(conn)
            result = []
            for document in documents:
                history = await versions.list_for_document(document.id)
                result.append(
                    {
                        **document.to_dict(),
                        "latestVersionNo": history[-1].version_no if history else None,
                    }
                )
        return result

    async def list_versions(
        self, principal: AuthenticatedUser, document_id: str
    ) -> list[dict[str, Any]]:
        document = await self._load_document(principal, document_id)
        async with tenant_context(self._pool, document.tenant_id) as conn:
            versions = await DocumentVersionsRepository(conn).list_for_document(document.id)
        return [version.to_dict() for version in versions]

    async def list_kb_versions(
        self, principal: AuthenticatedUser, kb_id: str
    ) -> list[dict[str, Any]]:
        kb = await self._load_kb(principal, kb_id)
        async with tenant_context(self._pool, kb.tenant_id) as conn:
            versions = await KnowledgeBaseVersionsRepository(conn).list_for_kb(kb.id)
        return versions

    async def publish(
        self,
        principal: AuthenticatedUser,
        kb_id: str,
        version_ids: list[str] | None,
    ) -> dict[str, Any]:
        kb = await self._load_kb(principal, kb_id)
        async with tenant_context(self._pool, kb.tenant_id) as conn:
            versions = await DocumentVersionsRepository(conn).ready_versions_for_kb(
                kb.id, version_ids
            )
            if version_ids is not None and len(versions) != len(set(version_ids)):
                raise AppError(
                    400, "PARAM_INVALID", "some versions are not ready or not in this base"
                )
            snapshot = {
                "documents": [
                    {
                        "documentId": version.document_id,
                        "versionId": version.id,
                        "versionNo": version.version_no,
                        "checksum": version.checksum,
                    }
                    for version in versions
                ]
            }
            result = await KnowledgeBaseVersionsRepository(conn).publish(
                knowledge_base=kb, snapshot=snapshot, created_by=principal.user_id
            )
        return result

    # --- Worker 处理 ----------------------------------------------------------

    async def handle_ingest(self, event: OutboxEvent) -> str:
        job_id = event.payload.get("job_id")
        tenant_id = event.tenant_id
        if not job_id or not tenant_id:
            raise ProcessingError("ingest event is incomplete", permanent=True)
        async with tenant_context(self._pool, tenant_id) as conn:
            job = await IngestionJobsRepository(conn).find_by_id(str(job_id))
            if job is None:
                return "skipped"
            if job.status == "succeeded":
                return "skipped"
            document = await DocumentsRepository(conn).find_by_id(job.document_id or "")
        if document is None or not job.storage_key:
            await self._fail_job(tenant_id, job, "document or storage key missing")
            return "failed"

        version: DocumentVersionRecord | None = None
        try:
            store = await self._ensure_store()
            content = await store.get(job.storage_key)
            await self._set_stage(tenant_id, job.id, "parse", 25)
            parsed = parse_document(
                content,
                document.name,
                timeout_seconds=self._settings.ingest_parse_timeout_seconds,
                isolated=self._parser_isolated,
            )
            async with tenant_context(self._pool, tenant_id) as conn:
                versions_repo = DocumentVersionsRepository(conn)
                version = await versions_repo.latest_draft(document.id)
                if version is None:
                    raise IngestError("parse_failed", "draft version is missing")
                await versions_repo.set_parser(version.id, parsed.parser)
            await self._set_stage(tenant_id, job.id, "chunk", 50)
            chunks = chunk_document(parsed)
            if not chunks:
                raise IngestError("parse_failed", "document has no extractable text")
            await self._set_stage(tenant_id, job.id, "embed", 75)
            vectors = await self._embed_texts(
                [chunk.content for chunk in chunks],
                tenant_id=document.tenant_id,
                workspace_id=document.workspace_id,
            )
            payload = [
                {
                    "content": chunk.content,
                    "heading_path": chunk.heading_path,
                    "page_no": chunk.page_no,
                    "char_start": chunk.char_start,
                    "char_end": chunk.char_end,
                    "embedding": vector,
                }
                for chunk, vector in zip(chunks, vectors, strict=True)
            ]
            async with tenant_context(self._pool, tenant_id) as conn:
                await ChunksRepository(conn).replace_all(
                    document_version=version, chunks=payload
                )
                await DocumentVersionsRepository(conn).mark_ready(version.id)
                await IngestionJobsRepository(conn).set_stage(job.id, "finalize", 95)
                await IngestionJobsRepository(conn).mark_succeeded(job.id)
            return "succeeded"
        except IngestError as exc:
            await self._fail_job(tenant_id, job, str(exc), version)
            return f"failed:{exc.code}"
        except ModelUnavailable as exc:
            await self._fail_job(tenant_id, job, str(exc), version)
            raise ProcessingError(str(exc), permanent=False) from exc
        except ObjectStoreError as exc:
            await self._fail_job(tenant_id, job, str(exc), version)
            raise ProcessingError(str(exc), permanent=False) from exc

    # --- 内部 -----------------------------------------------------------------

    async def _ensure_store(self) -> ObjectStore:
        if self._store is None:
            if not self._settings.s3_endpoint:
                raise AppError(
                    503, "SYS_DEPENDENCY_UNAVAILABLE", "object storage is not configured"
                )
            self._store = S3ObjectStore(
                endpoint=self._settings.s3_endpoint,
                bucket=self._settings.s3_bucket,
                access_key=self._settings.s3_access_key,
                secret_key=self._settings.s3_secret_key,
                region=self._settings.s3_region,
            )
            self._bucket_ready = False
        if not self._bucket_ready:
            ensure = getattr(self._store, "ensure_bucket", None)
            if ensure is not None:
                try:
                    await ensure()
                except ObjectStoreError as exc:
                    raise AppError(
                        503, "SYS_DEPENDENCY_UNAVAILABLE", "object storage unavailable"
                    ) from exc
            self._bucket_ready = True
        return self._store

    async def _embed_texts(
        self, texts: list[str], *, tenant_id: str, workspace_id: str
    ) -> list[list[float]]:
        if self._embedding is not None:
            return await self._embedding.embed(texts)
        result = await self._gateway_for().embed(
            texts, UsageContext(tenant_id=tenant_id, workspace_id=workspace_id)
        )
        return result.vectors

    def _gateway_for(self) -> ModelGateway:
        if self._gateway is None:
            self._gateway = ModelGateway(self._pool, self._settings, self._logger)
        return self._gateway

    async def _set_stage(self, tenant_id: str, job_id: str, stage: str, progress: int) -> None:
        async with tenant_context(self._pool, tenant_id) as conn:
            await IngestionJobsRepository(conn).set_stage(job_id, stage, progress)

    async def _fail_job(
        self,
        tenant_id: str,
        job: IngestionJobRecord,
        error: str,
        version: DocumentVersionRecord | None = None,
    ) -> None:
        async with tenant_context(self._pool, tenant_id) as conn:
            await IngestionJobsRepository(conn).mark_failed(job.id, error)
            if version is not None:
                await DocumentVersionsRepository(conn).mark_failed(version.id)

    async def _tenant_of(self, principal: AuthenticatedUser, workspace_id: str) -> str:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            from ..tenant.repositories import WorkspacesRepository

            workspace = await WorkspacesRepository(conn).find_by_id(workspace_id)
        if workspace is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "workspace not found")
        return workspace.tenant_id

    async def _load_kb(self, principal: AuthenticatedUser, kb_id: str) -> Any:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            kb = await KnowledgeBasesRepository(conn).find_by_id(kb_id)
        if kb is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "knowledge base not found")
        return kb

    async def _load_document(self, principal: AuthenticatedUser, document_id: str) -> Any:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            document = await DocumentsRepository(conn).find_by_id(document_id)
        if document is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "document not found")
        return document


class KnowledgeIngestHandler:
    """Worker 事件处理器：执行知识摄取流水线。"""

    def __init__(self, service: KnowledgeService) -> None:
        self._service = service

    async def handle(self, event: OutboxEvent) -> str:
        return await self._service.handle_ingest(event)


def _extension(filename: str) -> str:
    lowered = filename.lower()
    dot = lowered.rfind(".")
    return "" if dot < 0 else lowered[dot:]


def _filename_from_url(url: str) -> str:
    path = httpx.URL(url).path or "/"
    name = path.rsplit("/", 1)[-1] or "page.html"
    if "." not in name:
        return f"{name}.html"
    return name
