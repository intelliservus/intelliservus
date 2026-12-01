# Proposal

## Why

客服主管和 AI 运营处理接管、A1 草稿、离线留言与工具审批时，必须在协作页手工粘贴会话 UUID；草稿还只能按单个会话查询，无法看到“当前有哪些待处理”。这不是一个可用的主管工作入口，也无法在高峰期排优先级。

## What Changes

- 新增工作空间级待确认草稿查询：`GET /workspaces/{id}/reply-drafts`，支持状态过滤与 cursor 分页。
- 新增「待办中心」页面：按接管、A1 草稿、离线留言、工具审批、失败 Run 分组展示待处理项与数量。
- 选中待办项后在侧栏处理：确认/拒绝草稿、批准/拒绝工具、认领/关闭离线留言；不再要求粘贴 UUID。
- 提供到 Chatwoot 会话的可配置深链；无法构造链接时提供复制会话 ID。
- 复用现有接管、审批与离线接口；不重写 Chatwoot 会话 UI。
- **BREAKING**：无。原协作页与按会话查询草稿保留。

## Capabilities

### New Capabilities

（无）

### Modified Capabilities

- `agent-runtime`：新增「工作空间待确认草稿列表」要求（只读、cursor、租户隔离）。
- `web-console`：新增「主管待办队列」要求。

## Impact

- `apps/saas-api`：草稿列表端点、repository 查询、cursor 复用、索引迁移、OpenAPI 与测试。
- `apps/web-console`：待办中心页面、队列组件、Chatwoot 深链配置、E2E。
- 依赖 `0037` 的全局范围上下文；不新增会话/消息 UI。
