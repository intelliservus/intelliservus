# Proposal

## Why

`0027` 已交付知识库与工具页面，模型与运行仍是占位页。模型供应商/配置管理 API、Run 详情/Trace/取消 API 均已存在，但只能通过 API 验证；控制台无法查看一次运行的完整链路或取消在途 Run。

## What Changes

- 模型页面（平台管理员）：模型供应商列表与创建（名称、类型、base URL、API key）；模型配置列表与创建（名称、供应商、模型名、temperature、max tokens）。凭证只显示掩码。
- 运行页面：按 Run ID 查询；展示 Run 详情与全链路 Trace；对 `queued`/`running` Run 提供取消（二次确认）。
- 权限感知：`model:read/manage`、`run:read/cancel`。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `web-console`: 增加模型配置页面与 Run 查询/Trace/取消页面。

## Impact

- 代码：`apps/web-console/src/features/models/`、`features/runs/`。
- 接口：消费既有 `/model-providers`、`/model-configs`、`/agent-runs/{id}`、`/agent-runs/{id}/trace`、`/agent-runs/{id}/cancel`。
- 依赖：复用页面状态、确认对话框、表单封装与生成类型。
- 数据：无后端变更。

## Out of Scope

- Run 列表：后端没有 `GET /agent-runs` 列表端点；本切片按 Run ID 查询。
- Run 草稿确认/拒绝：属于自治流程，另行安排。
- 模型供应商/配置的编辑与删除：后端未提供 PATCH/DELETE。
- 实时运行状态刷新与 Trace 可视化图。

## Acceptance

- 平台管理员可创建供应商与模型配置，列表显示掩码。
- 输入 Run ID 可查看详情与 Webhook→Run→模型→检索→工具→发送各段 Trace。
- 对可取消 Run 执行取消，需二次确认；取消后状态刷新。
- 无权限角色看不到写操作；后端 403 显示为错误。
- Playwright 覆盖「登录 → 模型创建」与「登录 → Run 查询/取消」主路径。
