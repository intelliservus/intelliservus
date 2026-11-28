# Proposal

## Why

M2 的知识能力还停在纸面：`knowledge` schema 不存在，`AgentVersion` 快照里的 `knowledge_base_version_id` 永远是空值，§8.1 的摄取流水线没有任何实现，AC-KB-01（PDF/Word/Markdown/TXT/URL 各 3 份导入成功、来源可追踪）无从验证。`0007` 的 A0 运行时也因此只能做"无依据"的影子建议。

ADR-008 已关闭：pgvector 0.8 + `bge-m3`（1024 维）+ 向量/关键词 RRF，本变更按该结论落地摄取侧。

## What Changes

- 基础设施：平台 Postgres 换成 pgvector 镜像（Compose 与 CI 同步），新增 S3 兼容对象存储（本地/CI 用 `adobe/s3mock`，生产指向 MinIO/S3）与 S3 客户端配置，新增解析与 embedding 依赖。
- 建立 `knowledge` schema：`knowledge_bases`、`documents`、`document_versions`（不可变，含 checksum）、`chunks`（`vector(1024)` + `tsvector`）、`knowledge_base_versions`（发布快照）、`ingestion_jobs`（阶段、进度、错误），全部启用 RLS。
- 摄取流水线：上传或 URL 提交 → 类型/大小校验 → 原件入对象存储 → 持久化任务 → 子进程解析（超时与资源上限）→ 清洗 → 切分（400–600 tokens，重叠 80）→ 批量 embedding → 写入 chunks → 生成不可变文档版本。每个阶段可重入，失败从当前阶段继续。
- URL 来源：按 §8.5 实现最小 SSRF 守卫（仅 http/https、端口 80/443、每次跳转重新校验、≤5 次跳转、≤5MB、15s 超时、不携带凭证、robots 可配置）；`0013` 落地后替换为统一出站层。
- 发布：`POST /kb/{id}/publish` 把选定的就绪文档版本快照为新的 `KnowledgeBaseVersion`，历史快照不可变。
- 渠道 API：`GET/POST /workspaces/{id}/knowledge-bases`、`POST /kb/{id}/documents`（文件或 URL）、`GET /kb/{id}/documents`、`GET /documents/{id}/versions`、`POST /kb/{id}/publish`；权限点 `knowledge:read` / `knowledge:manage`。
- 契约：扩展 `packages/api-contracts/openapi.yaml` 并生成类型。

## Capabilities

### New Capabilities

- `knowledge`：知识库与文档的版本化摄取、文件与网页来源、解析与切分、向量化、发布快照与租户隔离。

### Modified Capabilities

- 无。`agent-management` 对知识库版本的引用校验留到 `0009`（检索需要时一起收紧）。

## Impact

- **代码**：`apps/saas-api` 新增 `modules/knowledge/`（存储、解析、切分、embedding、任务、服务、路由）；Worker 增加 `knowledge.ingest` 分派。
- **接口**：新增知识库与文档端点（含两个读取端点，§12.3 需同步补充）。
- **数据**：新增 `knowledge` schema 六张表、pgvector 扩展、两个权限点。
- **基础设施**：Compose 平台库改镜像、新增 s3mock 服务（S3 兼容替身）；CI Postgres 服务改 pgvector 镜像。
- **配置**：`S3_*`、`EMBEDDING_*`、`INGEST_*`（大小、超时、切分参数、抓取限制）。
- **文档**：事实源 §19 M2、附录 B、§12.3、§20.9；ADR-008 已在本次规划中关闭。
- **前置依赖**：`0003`（租户/RBAC）、ADR-008（已定）。
- **后续依赖**：`0009` 读取 chunks 做检索并以 `knowledge_base_version_id` 绑定 Agent 版本；`0013` 接管 URL 出站；`0010` 统一 embedding 供应商。

## Out of Scope

- **不做检索与引用**：向量/关键词查询、RRF 融合与 AC-KB-02 的引用定位属于 `0009`。
- **不做 AgentVersion 的知识库版本绑定校验**：留到 `0009` 与检索一起收紧。
- **不做正式 embedding 供应商适配与计费**：只固定 `EmbeddingClient` 协议与一个 HTTP 实现，`0010` 统一。
- **不做容器级解析隔离**：本变更用子进程 + 超时/内存上限实现隔离；更强的沙箱与资源隔离纳入 `0021` 的安全加固。
- **不做对象存储的生命周期与冷备**：`0022` 的运维项。
- **不做控制台页面**：延续 API-only 节奏。
- **不建独立的 `embeddings` 表**：§8.3.1 已把向量列放在 `chunks` 上；§3.2 的表清单在本变更归档时同步修订。
