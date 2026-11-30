# Design

## Context

- `agent.agent_runs` 目前只按 `conversation_id` 有索引；`tooling.tool_executions` 有 `agent_run_id` 与租户索引；`knowledge.knowledge_base_versions` 有知识库外键。
- 现有仓储已有 `ToolVersionsRepository`、`ExecutionsRepository.list_for_run`、`KnowledgeBaseVersionsRepository.find_snapshot`，但缺少列表方法。
- 前端已有 cursor 分页 hook；Run/执行列表需要后端返回 `{items, next_cursor}`。

## Goals / Non-Goals

**Goals:**

- 为控制台提供稳定的只读查询端点。
- 复用现有 cursor 语义与 RLS/权限模型。

**Non-Goals:**

- 聚合统计、导出、写操作。
- 跨工作空间查询。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| Run 分页 | array / cursor | **cursor + limit** | 事实源 §12.1；Run 数量会增长 |
| 执行记录分页 | array / cursor | **cursor + limit** | 执行记录会增长 |
| 版本列表分页 | cursor / array | **array** | 版本数量小；与既有列表一致 |
| cursor 排序 | `(created_at, id)` | **created_at DESC, id DESC** | 稳定、可索引 |
| 过滤 | 服务端 / 客户端 | **服务端** | 避免全量传输 |
| 响应结构 | 数组 / `{items,next_cursor}` | **数组用于版本；分页用于 Run/执行** | 与前端 hook 一致 |

## Interfaces

- `GET /workspaces/{id}/agent-runs?limit=20&cursor=&conversation_id=&state=` → `{items: AgentRun[], next_cursor}`
- `GET /tools/{id}/versions` → `ToolVersion[]`
- `GET /tools/{id}/executions?limit=20&cursor=&state=` → `{items: ToolExecution[], next_cursor}`
- `GET /kb/{id}/versions` → `KnowledgeBaseVersion[]`

## Indexes

- `agent.agent_runs (workspace_id, created_at DESC, id DESC)`
- `tooling.tool_executions (tool_version_id, created_at DESC, id DESC)` 或 `(tool_id?, ...)`；执行表无 `tool_id`，需 join `tool_versions`，或按 `tool_version_id` 过滤后排序。
- 知识库版本已有 `(knowledge_base_id, version_no)` 需求，补充索引如有缺失。

## Failure Modes

- 非法 cursor：400 `PARAM_INVALID`。
- 404：工作空间/工具/知识库不存在或越权。
- 空列表：200。

## Risks / Trade-offs

- **工具执行按 tool 过滤需要 join** → 用 `tool_version_id IN (SELECT id FROM tool_versions WHERE tool_id=?)`，确保索引可用。
- **Run 列表字段** → 返回摘要即可，避免携带 output_draft 等大字段。
- **版本列表不分页** → 版本数量受发布节奏限制，后续必要时再加 cursor。

## Migration Plan

- 只新增索引与读端点；无数据迁移。
- 回滚：删除路由与索引。

## Open Questions

- 工具执行列表是否需要按 `agent_run_id` 过滤；首版只提供 `state`，如控制台需要再补。
