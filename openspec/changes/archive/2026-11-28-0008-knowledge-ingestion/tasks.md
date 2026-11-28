# Tasks

## 1. 基座与数据

- [x] 1.1 基础设施与依赖：平台库换 `pgvector/pgvector:0.8.7-pg16`（Compose 与 CI 同步）、新增 MinIO 服务、加入 `boto3`/`pypdf`/`python-docx`，并新增 `S3_*`、`EMBEDDING_*`、`INGEST_*` 配置；验证：`docker compose up -d` 后三个服务健康，CI 的迁移步骤在新镜像上通过
- [x] 1.2 新增迁移 `0012-knowledge-schema.sql`：`CREATE EXTENSION vector`、`knowledge_bases`/`documents`/`document_versions`/`chunks`（`vector(1024)` + `tsv`）/`knowledge_base_versions`/`ingestion_jobs`、不可变触发器与 RLS；验证：空库迁移成功、重复执行幂等，版本行 UPDATE/DELETE 被拒绝
- [x] 1.3 新增迁移 `0013-knowledge-permissions.sql`：插入 `knowledge:read` / `knowledge:manage` 并回填存量角色；验证：存量 `tenant_admin` 拿到 manage、`agent` 拿到 read
- [x] 1.4 在 `modules/knowledge/repositories.py` 实现知识库、文档、版本、chunk 与任务的读写；验证：pytest 覆盖名称唯一、版本号并发取号、租户隔离

## 2. 摄取流水线

- [x] 2.1 实现 `ObjectStore`（S3/MinIO）与 sha256 校验，启动时幂等建桶；验证：写入后可读回、key 带租户/工作空间前缀、删除生效
- [x] 2.2 实现文件校验（魔数嗅探、大小、压缩包限制）与子进程解析（PDF/DOCX/MD/TXT/HTML，60s 超时、512MB 上限）；验证：五种格式各有用例，伪造扩展名与超限输入被拒
- [x] 2.3 实现 URL 抓取守卫（scheme/端口、私网与回环拦截、≤5 次跳转、≤5MB、15s、robots 开关）；验证：内网、回环、跳转超限、超大响应、超时各一条负向用例
- [x] 2.4 实现切分（400–600 tokens、重叠 80、标题路径/页码/字符区间）；验证：边界长度、重叠与元数据字段
- [x] 2.5 实现 `EmbeddingClient`（HTTP + 测试假实现，维度校验 1024、批量 32）；验证：批量顺序、维度不符与不可用的失败路径
- [x] 2.6 实现摄取任务流水线（`store → parse → chunk → embed → finalize`）与 Worker 分派 `knowledge.ingest`；验证：阶段失败可从当前阶段重试，重复事件不产生重复 chunk 或第二个版本
- [x] 2.7 实现发布快照 `POST /kb/{id}/publish`（可选版本清单，缺省取全部 ready）；验证：快照不可变、非法或不属该库的版本返回 400

## 3. API 与契约

- [x] 3.1 实现 `GET/POST /workspaces/{id}/knowledge-bases`、`POST /kb/{id}/documents`（文件或 URL）、`GET /kb/{id}/documents`、`GET /documents/{id}/versions`；验证：201/200/400/404/409 各有用例
- [x] 3.2 接入 `knowledge:read` / `knowledge:manage`、租户隔离与配额（单文件 20MB、每库文档数上限）；验证：跨租户 404、无权限 403、超限 400/429
- [x] 3.3 扩展 `packages/api-contracts/openapi.yaml`（含两个读取端点）并生成类型；验证：`pnpm --filter @intelliservus/api-contracts generate` 后 `git diff --exit-code` 通过

## 4. 验证与文档

- [x] 4.1 AC-KB-01：PDF/Word/Markdown/TXT/URL 各 3 份样例全部导入成功，且文档与版本可追溯到来源；验证：`uv run pytest tests/test_knowledge_ingestion.py` 通过并输出用例清单
- [x] 4.2 版本与 chunk 不可变、来源可追溯的集成测试：同内容二次摄取产生新版本、旧 chunk 不变，`document_versions` 记录 checksum 与存储键
- [x] 4.3 真实栈验证：MinIO + Worker + 确定性假 embedding，上传五种来源 → 发布 KB 版本，记录查询结果
- [x] 4.4 回写文档：事实源 §19 M2 勾选「知识导入 5 种来源」、附录 B、§12.3 增加两个读取端点、§3.2 修订 `embeddings` 表说明、§20.9 完成记录；`openspec/project.md` 补充 `knowledge` 模块与 `S3_*`/`EMBEDDING_*` 配置；验证：`openspec validate 0008-knowledge-ingestion --strict` 通过

## Workflow follow-up

- 全部任务完成并通过评审后归档变更，合并 `knowledge` 增量到 `openspec/specs/`。
- 归档前确认 `0009-knowledge-retrieval` 的 proposal 已引用 `chunks.embedding`、`knowledge_base_versions.snapshot_json` 与 `EmbeddingClient`（查询向量必须同模型同维度）。
