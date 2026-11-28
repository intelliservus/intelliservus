"""检索压测：生成合成 chunk 并测量检索延迟（AC-KB-03）。

用法（在 apps/saas-api 下）：

    DATABASE_URL=postgres://... uv run python scripts/bench_retrieval.py --rows 200000

脚本使用平台所有者连接、平台作用域，结束后默认清理生成的租户数据。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import time

import psycopg

from saas_api.common.config import Settings
from saas_api.database.pool import create_pool
from saas_api.modules.knowledge.embedding import HashEmbeddingClient
from saas_api.modules.knowledge.retrieval import RetrievalService

TENANT_NAME = "bench-retrieval"
VECTOR_EXPR = (
    "(ARRAY[(g %% 997)::float8 / 997.0, (g %% 89)::float8 / 89.0]"
    " || array_fill(0.0, ARRAY[1022]))::real[]::vector"
)


def _scalar(row: tuple[object, ...] | None) -> object:
    if row is None:
        raise RuntimeError("expected a row from seed statement")
    return row[0]


async def seed(dsn: str, rows: int) -> dict[str, str]:
    async with await psycopg.AsyncConnection.connect(dsn) as conn:
        async with conn.transaction():
            # 压测需要 DROP/CREATE INDEX，必须以所有者身份执行；不使用应用角色。
            await conn.execute("SELECT set_config('app.scope', 'platform', true)")

            async def scalar(sql: str, params: list[object]) -> object:
                return _scalar(await (await conn.execute(sql, params)).fetchone())

            tenant_id = await scalar(
                "INSERT INTO tenant.tenants (name) VALUES (%s) RETURNING id",
                [TENANT_NAME],
            )
            workspace_id = await scalar(
                "INSERT INTO tenant.workspaces (tenant_id, name) "
                "VALUES (%s, 'bench') RETURNING id",
                [tenant_id],
            )
            kb_id = await scalar(
                "INSERT INTO knowledge.knowledge_bases (tenant_id, workspace_id, name) "
                "VALUES (%s, %s, %s) RETURNING id",
                [tenant_id, workspace_id, "bench-kb"],
            )
            document_id = await scalar(
                "INSERT INTO knowledge.documents "
                "(tenant_id, workspace_id, knowledge_base_id, name, source_type) "
                "VALUES (%s, %s, %s, 'bench.txt', 'file') RETURNING id",
                [tenant_id, workspace_id, kb_id],
            )
            version_id = await scalar(
                "INSERT INTO knowledge.document_versions "
                "(document_id, tenant_id, workspace_id, knowledge_base_id, "
                " version_no, checksum, storage_key, parser, status) "
                "VALUES (%s, %s, %s, %s, 1, 'sha256:bench', 'bench', 'text', 'ready') "
                "RETURNING id",
                [document_id, tenant_id, workspace_id, kb_id],
            )
            snapshot = {
                "documents": [
                    {
                        "documentId": str(document_id),
                        "versionId": str(version_id),
                        "versionNo": 1,
                        "checksum": "sha256:bench",
                    }
                ]
            }
            kb_version_id = await scalar(
                "INSERT INTO knowledge.knowledge_base_versions "
                "(knowledge_base_id, tenant_id, workspace_id, version_no, snapshot_json) "
                "VALUES (%s, %s, %s, 1, %s) RETURNING id",
                [kb_id, tenant_id, workspace_id, json.dumps(snapshot)],
            )

            # 先去掉检索索引再批量灌数据，最后重建；否则逐行维护 HNSW 会让灌数慢一个数量级。
            await conn.execute("DROP INDEX IF EXISTS knowledge.knowledge_chunks_embedding_idx")
            await conn.execute("DROP INDEX IF EXISTS knowledge.knowledge_chunks_trgm_idx")

            started = time.perf_counter()
            await conn.execute(
                f"""
                INSERT INTO knowledge.chunks
                  (tenant_id, workspace_id, knowledge_base_id, document_version_id,
                   chunk_index, content, heading_path, page_no, embedding, tsv)
                SELECT %s, %s, %s, %s, g,
                       'chunk ' || g || ' ' || md5(g::text), 'Section', 1,
                       {VECTOR_EXPR},
                       to_tsvector('simple', 'chunk ' || g || ' ' || md5(g::text))
                  FROM generate_series(1, %s) AS g
                """,
                [tenant_id, workspace_id, kb_id, version_id, rows],
            )
            await conn.execute("SET LOCAL maintenance_work_mem = '256MB'")
            await conn.execute("SET LOCAL max_parallel_maintenance_workers = 0")
            await conn.execute(
                "CREATE INDEX knowledge_chunks_embedding_idx ON knowledge.chunks "
                "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
            )
            await conn.execute(
                "CREATE INDEX knowledge_chunks_trgm_idx ON knowledge.chunks "
                "USING gin (content gin_trgm_ops)"
            )
            await conn.execute("ANALYZE knowledge.chunks")
            elapsed = time.perf_counter() - started
            print(f"seeded {rows} chunks and rebuilt indexes in {elapsed:.1f}s")
    return {
        "tenant_id": str(tenant_id),
        "workspace_id": str(workspace_id),
        "kb_version_id": str(kb_version_id),
    }


def _query_text(index: int) -> str:
    import hashlib

    return f"chunk {index} " + hashlib.md5(str(index).encode()).hexdigest()


def percentiles(values: list[float]) -> dict[str, float]:
    values = sorted(values)
    def at(p: float) -> float:
        index = min(len(values) - 1, int(round(p * (len(values) - 1))))
        return round(values[index], 2)
    return {
        "p50": at(0.50),
        "p90": at(0.90),
        "p95": at(0.95),
        "p99": at(0.99),
        "mean": round(statistics.fmean(values), 2),
    }


async def measure(dsn: str, seeded: dict[str, str], queries: int) -> dict[str, float]:
    settings = Settings(
        app_env="test",
        database_url=dsn,
        jwt_secret="a" * 32,
        allowed_origins=["http://localhost"],
        embedding_dimensions=1024,
    )
    pool = create_pool(dsn, max_size=4)
    await pool.open()
    service = RetrievalService(pool, settings, embedding_client=HashEmbeddingClient(1024))
    latencies: list[float] = []
    try:
        for index in range(queries):
            started = time.perf_counter()
            await service.retrieve(
                tenant_id=seeded["tenant_id"],
                workspace_id=seeded["workspace_id"],
                knowledge_base_version_id=seeded["kb_version_id"],
                query=_query_text(index + 1),
            )
            latencies.append((time.perf_counter() - started) * 1000)
    finally:
        await pool.close()
    return percentiles(latencies)


async def cleanup(dsn: str, tenant_id: str) -> None:
    async with await psycopg.AsyncConnection.connect(dsn) as conn:
        async with conn.transaction():
            # 清理需要绕过知识版本的不可变触发器；仅用于压测数据。必须以所有者身份设置。
            await conn.execute("SET LOCAL session_replication_role = replica")
            await conn.execute("SET LOCAL ROLE saas_app")
            await conn.execute("SELECT set_config('app.scope', 'platform', true)")
            await conn.execute("DELETE FROM knowledge.chunks WHERE tenant_id = %s", [tenant_id])
            await conn.execute(
                "DELETE FROM knowledge.document_versions WHERE tenant_id = %s", [tenant_id]
            )
            await conn.execute(
                "DELETE FROM knowledge.documents WHERE tenant_id = %s", [tenant_id]
            )
            await conn.execute(
                "DELETE FROM knowledge.knowledge_base_versions WHERE tenant_id = %s",
                [tenant_id],
            )
            await conn.execute(
                "DELETE FROM knowledge.knowledge_bases WHERE tenant_id = %s", [tenant_id]
            )
            await conn.execute(
                "DELETE FROM tenant.workspaces WHERE tenant_id = %s", [tenant_id]
            )
            await conn.execute("DELETE FROM tenant.tenants WHERE id = %s", [tenant_id])


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=200_000)
    parser.add_argument("--queries", type=int, default=50)
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise SystemExit("DATABASE_URL is required")

    seeded = await seed(dsn, args.rows)
    try:
        result = await measure(dsn, seeded, args.queries)
        print(json.dumps({"rows": args.rows, **result}, ensure_ascii=False))
    finally:
        if not args.keep:
            await cleanup(dsn, seeded["tenant_id"])


if __name__ == "__main__":
    asyncio.run(main())
