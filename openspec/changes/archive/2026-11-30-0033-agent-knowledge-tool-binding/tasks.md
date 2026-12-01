# Tasks

## 1. 契约

- [x] 1.1 在 OpenAPI `UpdateAgentRequest` 增加 `knowledge_base_version_id` 与 `tool_version_ids`，重新生成 `schema.d.ts`。验证：diff 仅包含预期字段，`pnpm typecheck` 通过。

## 2. 页面

- [x] 2.1 在 Agent 详情页加载当前草稿绑定并只读展示。验证：现有绑定渲染测试通过。
- [x] 2.2 实现知识库选择与版本选择：加载工作空间 KB、按需加载已发布版本。验证：选择并保存测试通过。
- [x] 2.3 实现工具版本多选：加载工具、按需加载版本、勾选/取消。验证：多选与清空测试通过。
- [x] 2.4 保存绑定到 `PATCH /agents/{id}`，处理 400/403 与输入保留。验证：保存、清空、错误测试通过。

## 3. 权限与验收

- [x] 3.1 按 `agent:manage` 控制编辑；只读角色只展示。验证：权限测试通过。
- [x] 3.2 新增 Playwright：Agent 绑定知识库/工具 → 保存 → 创建版本。验证：`pnpm --filter web-console e2e` 通过。
- [x] 3.3 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。验证：全部通过。
- [x] 3.4 更新事实源 §12.3 与 §19 控制台说明。验证：`openspec validate --strict` 通过。

## Workflow follow-up

- 归档后把新增需求合并到 `web-console` 与 `agent-management` 主规格。
