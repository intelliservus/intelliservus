# Proposal

## Why

M4 的人工协作与自治能力（接管记录、接管设置、离线留言、A1 草稿确认/拒绝、工具审批）只有 API，没有控制台页面。人工客服与主管无法在页面处理 Q1 草稿、认领离线留言或审批高风险工具，只能通过 API 操作。

## What Changes

- 新增“协作”页面（按工作空间）：
  - 接管记录：列表展示原因、状态、请求方、尝试次数与错误。
  - A1 草稿：按会话 ID 查询草稿；编辑内容后确认发送，或填写原因拒绝。
  - 接管设置：时区、手动离线、恢复策略、离线留言提示、期望回复。
  - 离线留言：按状态过滤，认领与关闭。
  - 工具审批：待审批列表，批准或填写原因拒绝。
- 权限感知：`handoff:read/manage`、`run:confirm`、`tool:approve`。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `web-console`: 增加人工协作与自治处理页面。

## Impact

- 代码：`apps/web-console/src/features/collaboration/`，复用 `WorkspacePicker`、页面状态、确认对话框与 DataTable。
- 接口：消费既有 handoff、draft、tool-approvals、offline-messages 端点。
- 数据：无后端变更。

## Out of Scope

- 手动创建接管（`POST /conversations/{id}/handoff`）：由运行时规则或 Chatwoot 触发，页面只处理结果。
- 工作时间表/节假日编辑器与 Chatwoot team/assignee 映射：设置页首版只覆盖时区、手动离线、恢复策略与文案。
- 实时刷新、WebSocket、批量操作。
- T3 二次认证交互。

## Acceptance

- 可选择工作空间，查看接管记录与待审批工具。
- 可按会话 ID 查看草稿，修改后确认发送，或填写原因拒绝。
- 可保存接管设置；可认领/关闭离线留言；可批准/拒绝工具审批。
- 无对应权限不显示写操作；后端 403 显示为错误。
- Playwright 覆盖「登录 → 草稿确认」与「工具审批」主路径。
