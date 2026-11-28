# Design

## Context

见 `proposal.md`。影响实现的现状：

- `0008` 已写入 `knowledge.chunks`（`vector(1024)` + `tsv`）与不可变的 `knowledge_base_versions`；`agent_versions.snapshot_json` 有可空的 `knowledge_base_version_id`。
- `0007` 的 Runtime 在 Worker 进程内、由 outbox 触发，上下文由 `agent_runtime/context.py` 组装。
- pgvector 镜像已就位，但 `zhparser` 不可用；中文关键词只能走 `pg_trgm`。

## Goals / Non-Goals

**Goals:**

- 检索结果严格限定在目标 KB 版本内，隔离可被负向测试证明。
- 引用能一路回溯到 `document_version` 与 `chunk`，并出现在 Run 记录里。
- 200k chunk 的性能可以用脚本复现，不依赖人工环境。

**Non-Goals:**

- 不做重排、多查询变体、独立向量库、分词器定制。

## Decisions

### D1. 索引与列

`0014-retrieval-indexes.sql`：

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX knowledge_chunks_embedding_idx ON knowledge.chunks
  USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);
CREATE INDEX knowledge_chunks_trgm_idx ON knowledge.chunks
  USING gin (content gin_trgm_ops);
ALTER TABLE agent.agent_runs
  ADD COLUMN citations jsonb NOT NULL DEFAULT '[]'::jsonb,
  ADD COLUMN retrieval jsonb NOT NULL DEFAULT '{}'::jsonb;
```

- `tsv` 列保留但暂不作为关键词主路径（中文分词不可用）；关键词检索用 `pg_trgm` 的 `%` 与 `similarity()`。
- 向量索引先建在空/小表上，随数据增长；大表重建走 `0021` 的运维脚本。

### D2. 检索算法

`RetrievalService.retrieve(tenant_id, workspace_id, kb_version_id, query, top_k=8)`：

1. 读取 `knowledge_base_versions`（同租户），取 `snapshot_json.documents[].versionId` 作为文档版本集合；为空或未发布 → 返回空结果。
2. 用 `EmbeddingClient` 生成查询向量（与摄取同模型、同维度）。
3. 向量：`WHERE document_version_id = ANY(...) AND tenant_id = ... AND workspace_id = ... ORDER BY embedding <=> $q LIMIT 40`。
4. 关键词：`WHERE content % $q AND ... ORDER BY similarity(content, $q) DESC LIMIT 40`。
5. RRF：`score = Σ 1/(60 + rank)`，按融合分取前 `top_k`。
6. 无依据：记录向量候选的最高相似度；低于 0.35 → 返回空结果并标记 `empty=True`。
7. **执行角色与计划**：检索在 `saas_retrieval`（BYPASSRLS，仅两张表的 SELECT）下运行——RLS 会让非 leakproof 的 `%`/`<=>` 无法使用索引；向量 top-k 查询在同一事务内 `SET LOCAL enable_sort = off` 强制 HNSW，关键词查询前恢复。

引用结构（JSON，camelCase）：`{index, chunkId, documentVersionId, headingPath, pageNo, snippet, score}`；`snippet` 截断到 500 字符。

### D3. AgentVersion 绑定校验

在 `AgentService.create_version` 内、写版本前：若快照的 `knowledge_base_version_id` 非空，则在同一租户作用域查 `knowledge.knowledge_base_versions`，要求存在且 `workspace_id` 与 Agent 一致；否则 400 `PARAM_INVALID`。草稿允许保存任意 id（编辑期不阻断），只在冻结版本时校验。

### D4. Runtime 集成

`AgentRunService.handle_requested` 在加载历史后：

- 若快照绑定了 KB 版本 → 调 `RetrievalService.retrieve`；把 `citations` 与 `retrieval_meta` 放进图状态。
- `context.assemble_context` 新增检索块：带 `[来源 n]` 标记的数据块，预算 4,000 tokens，超出从末尾片段截断并记录。
- 图节点不变（prepare → generate → finalize），只扩展状态字段；`generate` 的系统提示明确"只依据给定的 `<knowledge_sources>` 作答，无来源时不得编造"。
- 终态写回时持久化 `citations` 与 `retrieval`（查询、top-k、候选数、耗时、`empty` 标记）。

### D5. 无依据行为

A0 不发送，因此"无依据"表现为：`retrieval_empty=true`、引用为空、提示词约束模型不要编造。是否拒答或转人工由后续自治等级（`0014`）决定，本变更只记录事实。

### D6. 查询接口

`GET /agent-runs/{id}` 的 `AgentRun` schema 增加 `citations: Citation[]` 与 `retrieval: object`；引用字段与 §8.3.2 的"[来源 n] 文档标题 / 版本 / 页码 / 片段"一致。

### D7. 性能脚本

`apps/saas-api/scripts/bench_retrieval.py`：

- 用合成向量（HashEmbedding）批量插入 200k chunk（可配），再执行 N 次检索。
- 输出 P50/P90/P95/P99 与候选数；结果记录在变更说明与 `docs/`（本地）。
- 不进入 CI；CI 只跑功能测试。

### D8. 内部合约

`POST /internal/v1/knowledge/retrieve` 按 ADR-005 保持"契约先行、进程内调用"：检索以模块函数提供，HTTP 端点不启用。

## Risks / Trade-offs

- [HNSW 后过滤导致召回下降] → 过滤条件包含文档版本集合，先按 workspace/版本缩小；召回不足时按 ADR-008 的分区与 `iterative_scan` 调优。
- [pg_trgm 对长文本的中文召回有限] → 作为向量检索的补充而非唯一路径；需要更好分词时引入定制镜像并在 ADR-008 记录。
- [本地 HashEmbedding 的语义无效] → 本地/CI 只验证链路；阈值行为用构造向量测试，真实阈值在接 bge-m3 后校准。
- [200k 数据插入耗时] → 压测脚本分批插入并允许复用已有数据；只在需要出数时运行。

## Migration Plan

1. `0014-retrieval-indexes.sql`：扩展、两个索引、`agent_runs` 两列。
2. 部署顺序：迁移 → Worker（检索在 Worker 内执行）→ API（查询接口返回新字段）。
3. 回滚：删索引与列；`pg_trgm` 扩展保留。
4. 压测：在独立库或本地栈运行 `bench_retrieval.py`，记录 P95。

## Open Questions

- top-k 是否按 Agent 配置（当前固定 8）——等 `0009` 之后的评测数据。
- 阈值 0.35 在 bge-m3 上的实际分布需要采样校准。
