# Design

## Context

见 `proposal.md` 与 ADR-008。影响实现的现状：

- 平台库当前是 `postgres:16-alpine`，没有 pgvector；Compose 与 CI 都需要换成 pgvector 镜像。
- `0007` 的 Worker 已支持多事件分派与退避重试，摄取任务可以复用同一套 outbox 机制。
- `AgentVersion` 快照中的 `knowledge_base_version_id` 目前恒为空——本变更先产出 KB 版本，绑定留到 `0009`。

## Goals / Non-Goals

**Goals:**

- 五种来源都能走完整流水线并留下可追溯的版本与来源信息。
- 失败可从阶段恢复，不产生重复 chunk 与半成品版本。
- 租户与工作空间过滤贯穿对象存储、chunk 与发布快照。

**Non-Goals:**

- 不做检索、引用、重排，也不做 AgentVersion 绑定。

## Decisions

### D1. `knowledge` schema

| 表 | 关键字段与约束 |
|---|---|
| `knowledge_bases` | `tenant_id, workspace_id, name, status`；`UNIQUE (workspace_id, name)` |
| `documents` | `knowledge_base_id`、`source_type`（`file`/`url`）、`source_uri`、`status` |
| `document_versions` | `document_id, version_no, checksum, storage_key, source_uri, parser, status`；`UNIQUE (document_id, version_no)`；不可变触发器 |
| `chunks` | `document_version_id, chunk_index, content, heading_path, page_no, char_start, char_end, embedding vector(1024), tsv tsvector`；`UNIQUE (document_version_id, chunk_index)` |
| `knowledge_base_versions` | `knowledge_base_id, version_no, snapshot_json, published_at`；`UNIQUE (knowledge_base_id, version_no)`；不可变触发器 |
| `ingestion_jobs` | `stage, progress, last_error, status, attempts` |

- `CREATE EXTENSION vector` 随迁移启用；HNSW 索引在 `0009` 建（本变更先保证列与数据写入正确，索引与调优随检索一起验收）。
- §3.2 列出的 `embeddings` 表**不单独创建**：§8.3.1 已把向量放在 `chunks.embedding`，归档时同步修订 §3.2。
- 全部表启用 `tenant_isolation` RLS。

### D2. 对象存储

`ObjectStore` 协议（`put`/`get`/`delete`），S3 兼容实现（boto3，指向 MinIO 或生产 S3）。

- Key 布局：`{tenant_id}/{workspace_id}/knowledge/documents/{document_id}/{version_id}/{filename}`，不可猜测且带租户前缀。
- 写入前计算 sha256，作为 `document_versions.checksum`；原件不可变，重新摄取产生新版本。
- 本地与 CI 的 MinIO 由 Compose/CI 提供，桶在启动时幂等创建。

### D3. 解析隔离

- 类型判定用魔数嗅探：`%PDF-`、DOCX 的 zip 结构 + `[Content_Types].xml`、HTML 的 `<html`/`<!doctype`、其余按 UTF-8 文本；扩展名只用于提示。
- 解析在独立子进程执行：`multiprocessing` + `spawn`，父进程等待上限 60s，子进程设置地址空间上限 512MB（Unix `resource.setrlimit`）。
- 子进程不使用网络与平台凭证；容器级网络隔离与更严格的沙箱写入 `0021` 的安全加固项，本变更在文档中标注该残留风险。
- 解析器：`pypdf`（PDF，按页提取并记录页码）、`python-docx`（DOCX 段落）、标准库 `html.parser`（HTML）、纯文本（Markdown/TXT）。

### D4. URL 抓取守卫

`fetch_url` 只使用 httpx，并逐跳校验：

1. scheme ∈ {http, https}，端口 ∈ {80, 443, 默认}；
2. 解析域名（`socket.getaddrinfo`），任一地址落在回环/私网/链路本地/保留/元数据段即拒绝；
3. 手动处理跳转，最多 5 次，每跳重新校验；
4. 流式读取，超过 5MB 立即中止；总超时 15s；
5. 不发送 Cookie 与平台凭证，固定 User-Agent；
6. `INGEST_ROBOTS_CHECK=true` 时先取 robots.txt 判断（豁免需显式配置并记录）。

**残留风险**：解析与连接之间仍存在 DNS 重绑定的 TOCTOU 窗口；`0013` 的受控连接器会以"解析即连接"消除它。本变更在抓取记录中保存最终 IP 与判定结果，便于事后审计。

### D5. 切分

- 目标 500 tokens（`ceil(字符/4)` 估算），上下界 400–600，重叠 80。
- 优先按段落/换行边界切分；Markdown 与 HTML 记录标题路径（`h1 > h2`），PDF 记录页码，字符区间相对抽取后的全文。
- chunk 永不跨版本复用：新版本重新切分并写入新行。

### D6. Embedding

`EmbeddingClient` 协议：`embed(texts: list[str]) -> list[list[float]]`。

- 默认实现走 HTTP，请求 `POST {EMBEDDING_BASE_URL}/v1/embeddings`，体为 `{model, input}`（OpenAI 兼容，bge-m3 服务通常支持）。
- 批量 32；校验返回维度必须为 1024，否则失败。
- 无凭据/不可用时抛 `EmbeddingUnavailable`，任务停在向量化阶段，不写文档版本。
- 测试与本地默认注入确定性假实现；真实端点由 `EMBEDDING_*` 配置。

### D7. 任务流水线

阶段：`store → parse → chunk → embed → finalize`。

- 上传时完成 `store` 并创建 `documents`、`ingestion_jobs` 与 outbox `knowledge.ingest`。
- `parse` 成功即创建 `document_versions`（`status = draft`）；`chunk` 在内存中完成；`embed` 计算全部向量后，在**一个事务**内先删除该版本的旧 chunk 再整体写入；`finalize` 把版本置 `ready`。
- 每个阶段结束更新 `ingestion_jobs.stage/progress`；握手失败由 Worker 的退避与死信处理，重入时从当前阶段继续。
- 重复事件由 `(document_id, version_no)` 与 `(document_version_id, chunk_index)` 唯一约束兜底。

### D8. 发布快照

`POST /kb/{id}/publish`：可选 `document_version_ids`（人工挑选 = 审核），缺省包含该知识库全部 `ready` 版本。生成 `version_no = max + 1`，`snapshot_json` 记录 `{documentId, versionId, versionNo, checksum}` 列表；不可变触发器保证历史快照不被改写。

### D9. API、权限与配额

- 权限点：`knowledge:read`（GET）、`knowledge:manage`（创建/上传/发布）；`tenant_admin` 两者、`agent` 只读、平台角色两者。
- 端点：`GET/POST /workspaces/{id}/knowledge-bases`、`POST /kb/{id}/documents`、`GET /kb/{id}/documents`、`GET /documents/{id}/versions`、`POST /kb/{id}/publish`。
- 配额（配置化）：单文件 ≤20MB、压缩包按 §8.4、每知识库文档数上限默认 500；超限 400 或 429。

## Risks / Trade-offs

- [切换 pgvector 镜像影响现有卷] → 同一 PG 大版本、镜像兼容；扩展创建随迁移执行，回滚只需 `DROP EXTENSION`（未建向量数据前）。
- [MinIO 增加本地依赖] → Compose 健康检查 + 桶初始化幂等；CI 用服务容器。
- [解析库的漏洞面] → 固定版本、子进程隔离、大小上限；解析器升级单独评审。
- [SSRF 守卫仍非完整出站层] → 记录最终 IP 与判定，`0013` 替换为受控连接器。
- [embedding 成本与可用性] → 批量、失败即停、测试用假实现；真实端点只在手动验证使用。

## Migration Plan

1. `0012-knowledge-schema.sql`：`CREATE EXTENSION vector`、六张表、不可变触发器、RLS、授权。
2. `0013-knowledge-permissions.sql`：插入 `knowledge:read` / `knowledge:manage` 并回填存量角色。
3. 基础设施：Compose 平台库换 `pgvector/pgvector:0.8.7-pg16`，新增 s3mock（S3 兼容替身）；CI 的 Postgres 服务同步换镜像。
4. 部署顺序：迁移 → MinIO 就绪 → `saas-api` → `saas-worker`。任务在 Worker 就绪前排队，不丢数据。
5. 回滚：先停 Worker，回滚 API，再按 down migration 删表；对象存储中的原件由运维清理。

## Open Questions

- 人工审核是否需要独立的状态机（draft/approved）：当前用"发布时选择版本"表达审核，等控制台页面落地再评估。
- 配额数值（文档数、单租户存储量）需要真实使用数据校准。
