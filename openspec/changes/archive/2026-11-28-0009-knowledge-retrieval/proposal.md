# Proposal

## Why

`0008` 已经把知识切分并向量化，但检索侧完全未接通：`agent_versions.knowledge_base_version_id` 从不校验也从不读取，`0007` 的 Runtime 在组装上下文时没有任何检索结果，AC-KB-02（引用可定位）、AC-KB-03（性能）、AC-KB-04（隔离）都无法验收，AC-OBS-01 的全链路也缺少"检索"这一段。

ADR-008 已定 pgvector 0.8 + `bge-m3` + 向量/关键词 RRF；本变更按该结论实现检索、引用与 Runtime 集成。

## What Changes

- 索引与数据：`knowledge.chunks` 建 HNSW 向量索引与 `pg_trgm` 关键词索引；`agent.agent_runs` 增加 `citations` 与 `retrieval` 两列用于追溯。
- 检索服务：查询 embedding → 向量 top-40 + 关键词 top-40 → RRF（k=60）融合 → top-8；严格限定在 `tenant_id` / `workspace_id` / 目标知识库版本的文档版本集合内。
- 无依据判定：最高向量相似度低于 0.35 时视为无依据，返回空结果并标记。
- AgentVersion 绑定：创建版本时校验 `knowledge_base_version_id` 存在、属于同一 Workspace 且已发布；运行只在该快照内检索。
- Runtime 集成：在 §7.3 的检索预算（4,000 tokens）内注入检索块；Run 记录结构化 `citations` 与检索元数据（查询、chunk、分数、耗时）；无依据时记录标记并按提示约束回答。
- 引用可定位：每条引用包含文档版本、chunk、标题路径/页码与片段，`GET /agent-runs/{id}` 可读取（AC-KB-02）。
- 隔离：跨租户检索结果必须为空（AC-KB-04）。
- 性能验收：提供可复现的 200k chunk 压测脚本，本地运行并记录 P95（AC-KB-03）；CI 不跑大数据量。

## Capabilities

### New Capabilities

- 无。

### Modified Capabilities

- `knowledge`：新增检索、融合排序、无依据判定与引用定位要求。
- `agent-management`：版本创建时校验知识库版本绑定。
- `agent-runtime`：检索注入、引用记录与无依据行为。

## Impact

- **代码**：`modules/knowledge/retrieval.py`；`agent_management.service` 增加绑定校验；`agent_runtime` 的 context/graph/service 接入检索；新增压测脚本。
- **数据**：HNSW 与 GIN 索引、`pg_trgm` 扩展；`agent_runs` 两个 jsonb 列。
- **接口**：`GET /agent-runs/{id}` 响应增加 `citations` 与检索摘要（OpenAPI 同步）。
- **文档**：事实源 §19 M2、§8.3 的落地说明、§12.4 内部检索契约的 in-process 说明、§20.9。
- **前置依赖**：`0007`（Runtime）、`0008`（chunks 与发布快照）、ADR-008（已定）。
- **后续依赖**：`0011` 工具段与 `0014` 发送段补齐 AC-OBS-01 的其余链路。

## Out of Scope

- **不做重排模型与多查询变体**：§8.3.2 标为可选，等评测数据再定。
- **不引入独立向量库**：ADR-008 的重评估条件未触发。
- **不做控制台检索页面**：延续 API-only 节奏。
- **不做 zhparser 分词**：镜像不含该扩展，本变更用 `pg_trgm` 兜底中文关键词；引入分词器需要定制镜像。
- **不做 AC-OBS-01 的工具与发送段**：分属 `0011` / `0014`。
