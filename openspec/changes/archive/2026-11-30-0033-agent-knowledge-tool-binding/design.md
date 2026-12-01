# Design

## Context

- 后端 `UpdateAgentRequest` DTO 已支持 `knowledge_base_version_id` 与 `tool_version_ids`，`normalize()` 会校验快照。
- OpenAPI 的 `UpdateAgentRequest` 缺少这两个字段；`AgentSnapshot` 已包含。
- `0032` 提供 `GET /kb/{id}/versions` 与 `GET /tools/{id}/versions`；现有知识库/工具列表端点可用于选择。
- Agent 详情页已有草稿表单，新增绑定区域。

## Goals / Non-Goals

**Goals:**

- 页面可选择并保存知识库版本与工具版本。
- 契约与后端 DTO 一致。

**Non-Goals:**

- 文档级选择、工具参数编辑、身份/评测绑定。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 知识库选择 | KB + 版本 / 直接版本 ID | **KB 选择 + 版本选择** | 版本按 KB 组织；避免手填 UUID |
| 工具选择 | 工具 + 版本多选 / 输入 ID | **工具版本多选** | 与快照字段一致 |
| 数据加载 | 一次性加载全部版本 / 按需加载 | **按需加载** | 先加载 KB/工具，选中后再加载版本 |
| 契约 | 仅前端断言 / 更新 OpenAPI | **更新 OpenAPI** | CI 契约检查；与后端一致 |
| 保存 | 独立端点 / 复用 PATCH | **复用 PATCH** | 后端已支持 |

## Interfaces

- `GET /workspaces/{id}/knowledge-bases` → `KnowledgeBase[]`
- `GET /kb/{id}/versions` → `KnowledgeBaseVersion[]`
- `GET /workspaces/{id}/tools` → `Tool[]`
- `GET /tools/{id}/versions` → `ToolVersion[]`
- `PATCH /agents/{id}` `{knowledge_base_version_id?, tool_version_ids?}`

## Failure Modes

- 未发布版本：后端 400，页面显示错误。
- 跨工作空间：后端 400。
- 列表加载失败：分区显示可重试错误，不影响其他草稿字段。

## Risks / Trade-offs

- **工具版本多选需要多次请求** → 首次加载工具列表，展开工具时再取版本；工具数量可控。
- **绑定只覆盖已发布 KB 版本** → 未发布版本不可选，符合运行时语义。
- **快照不可变** → 修改绑定只影响草稿，需重新创建版本才发布。

## Migration Plan

- 仅契约与页面变更；无数据迁移。
- 回滚：恢复 OpenAPI 与页面。

## Open Questions

- 是否需要展示每个工具版本的风险等级；首版显示版本号与风险，便于选择。
