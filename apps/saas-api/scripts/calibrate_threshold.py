"""检索阈值校准：采样查询与 chunk 的 top-1 相似度分位数。

用法（在 apps/saas-api 下）：

    uv run python scripts/calibrate_threshold.py \
      --tenant <uuid> --workspace <uuid> --kb-version <uuid> \
      --query "退款政策" --query "运费怎么算"

输出 P10/P50/P90 与建议阈值（默认取 P10 的保守值），不修改代码常量。
"""

from __future__ import annotations

import argparse
import asyncio
import os
import statistics

from saas_api.common.config import Settings
from saas_api.common.logging import JsonLogger
from saas_api.database.pool import create_pool
from saas_api.database.transaction import retrieval_context
from saas_api.modules.knowledge.repositories import KnowledgeBaseVersionsRepository
from saas_api.modules.knowledge.retrieval import _vector_search
from saas_api.modules.model_gateway.gateway import ModelGateway
from saas_api.modules.model_gateway.usage import UsageContext


def _percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round(p * (len(ordered) - 1))))
    return round(ordered[index], 4)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--kb-version", required=True)
    parser.add_argument("--query", action="append", default=[])
    args = parser.parse_args()
    if not args.query:
        raise SystemExit("at least one --query is required")

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise SystemExit("DATABASE_URL is required")
    settings = Settings(
        app_env="development",
        database_url=dsn,
        jwt_secret="calibration-placeholder-secret-32-chars",
        allowed_origins=["http://localhost"],
        model_provider=os.environ.get("MODEL_PROVIDER", "anthropic"),
        model_base_url=os.environ.get("MODEL_BASE_URL", "https://api.anthropic.com"),
        model_api_key=os.environ.get("MODEL_API_KEY", ""),
        model_pricing_json=os.environ.get("MODEL_PRICING_JSON", "{}"),
        embedding_provider=os.environ.get("EMBEDDING_PROVIDER", ""),
        embedding_base_url=os.environ.get("EMBEDDING_BASE_URL", ""),
        embedding_model=os.environ.get("EMBEDDING_MODEL", "bge-m3"),
        embedding_api_key=os.environ.get("EMBEDDING_API_KEY", ""),
        embedding_dimensions=int(os.environ.get("EMBEDDING_DIMENSIONS", "1024")),
    )
    pool = create_pool(settings.database_url, max_size=2)
    await pool.open()
    gateway = ModelGateway(pool, settings, JsonLogger("calibrate"))
    try:
        async with retrieval_context(pool, args.tenant) as conn:
            version = await KnowledgeBaseVersionsRepository(conn).find_snapshot(
                args.kb_version
            )
        if version is None:
            raise SystemExit("knowledge base version not found")
        version_ids = [
            str(item["versionId"]) for item in version["snapshot"].get("documents", [])
        ]
        usage = UsageContext(args.tenant, args.workspace)

        top_similarities: list[float] = []
        for query in args.query:
            embedded = await gateway.embed([query], usage)
            literal = "[" + ",".join(f"{value:.6f}" for value in embedded.vectors[0]) + "]"
            async with retrieval_context(pool, args.tenant) as conn:
                rows = await _vector_search(
                    conn, literal, args.tenant, args.workspace, version_ids, 1
                )
            if rows:
                top_similarities.append(float(rows[0]["similarity"]))

        if not top_similarities:
            print("no candidates returned")
            return
        print(
            {
                "queries": len(args.query),
                "top1_p10": _percentile(top_similarities, 0.10),
                "top1_p50": _percentile(top_similarities, 0.50),
                "top1_p90": _percentile(top_similarities, 0.90),
                "mean": round(statistics.fmean(top_similarities), 4),
                "current_threshold": 0.35,
            }
        )
    finally:
        await gateway.aclose()
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
