# Proposal

## Why

控制台后续页面需要读取 Run 列表、工具版本历史、工具执行记录与知识库版本，但后端目前没有这些查询端点：Run 只能按 ID 查询，工具/知识库只能看到创建结果，无法做最近运行、版本选择与执行排障。Agent 知识库/工具绑定也依赖这些列表。

## What Changes

- 新增 `GET /workspaces/{id}/agent-runs`：cursor + limit，支持 `conversation_id`、`state` 过滤。
- 新增 `GET /tools/{id}/versions`：工具不可变版本历史。
- 新增 `GET /tools/{id}/executions`：cursor + limit，支持 `state` 过滤。
- 新增 `GET /kb/{id}/versions`：知识库发布版本历史。
- 补充索引、OpenAPI 与生成类型。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `agent-runtime`: 增加 Run 列表查询。
- `tool-execution`: 增加工具版本历史与执行记录查询。
- `knowledge`: 增加知识库版本历史查询。

## Impact

- 代码：`modules/agent_runtime`、`modules/tooling`、`modules/knowledge` 的 repository/service/router。
- 数据：为 Run 与工具执行列表补充索引。
- 接口：新增 4 个查询端点。
- 依赖：无前置 change；为 `0033`（Agent 绑定）与 `0035`（工作台）提供数据。

## Out of Scope

- 写操作与状态变更。
- 全量导出、聚合统计、图表。
- 工具执行结果的完整输入输出（只返回摘要）。
- Run 的模型/检索/工具分段聚合（已有 Trace 端点）。

## Acceptance

- 4 个端点均按租户/工作空间隔离，权限点正确。
- cursor + limit 端点翻页稳定，过滤条件生效。
- 版本/执行列表返回稳定排序；空列表返回 200。
- OpenAPI 与生成类型同步，CI 契约检查通过。
