# Tasks

## 1. 数据与仓储

- [x] 1.1 新增迁移：`agent.agent_runs (workspace_id, created_at DESC, id DESC)` 与工具执行列表所需索引。验证：迁移可上/下滚，查询计划使用索引。
- [x] 1.2 `AgentRunsRepository.list_for_workspace`：cursor + limit、conversation/state 过滤、摘要投影。验证：仓储测试覆盖排序、过滤、翻页。
- [x] 1.3 `ToolVersionsRepository.list_for_tool` 与 `ExecutionsRepository.list_for_tool`：版本升序、执行 cursor + limit/state 过滤。验证：仓储测试通过。
- [x] 1.4 `KnowledgeBaseVersionsRepository.list_for_kb`：按版本号升序。验证：仓储测试通过。

## 2. 服务与接口

- [x] 2.1 新增 `GET /workspaces/{id}/agent-runs`（`run:read`），cursor 编解码与过滤。验证：接口测试覆盖成功、过滤、翻页、404。
- [x] 2.2 新增 `GET /tools/{id}/versions`（`tool:read`）。验证：接口测试覆盖成功、404、隔离。
- [x] 2.3 新增 `GET /tools/{id}/executions`（`tool:read`），cursor + state 过滤。验证：接口测试覆盖成功、过滤、翻页。
- [x] 2.4 新增 `GET /kb/{id}/versions`（`knowledge:read`）。验证：接口测试覆盖成功、空列表、404。

## 3. 契约与验收

- [x] 3.1 更新 OpenAPI 并生成 `schema.d.ts`。验证：`generate` 后 diff 干净。
- [x] 3.2 更新三个能力的 spec 增量并回写事实源 §12.3。验证：`openspec validate --strict` 通过。
- [x] 3.3 全量回归：`uv run ruff check .`、`uv run mypy`、`uv run pytest`。验证：全部通过。

## Workflow follow-up

- 归档后把新增需求合并到 `agent-runtime`、`tool-execution`、`knowledge` 主规格。
