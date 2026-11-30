# Design

## Context

- 接管 API：`GET /workspaces/{id}/handoffs`、`GET/PUT /workspaces/{id}/handoff-settings`、`GET /workspaces/{id}/offline-messages?status=`、`POST /offline-messages/{id}/claim|close`。
- 自治 API：`GET /conversations/{id}/drafts`、`POST /drafts/{id}/confirm|reject`、`GET /workspaces/{id}/tool-approvals`、`POST /tools/executions/{id}/approve|reject`。
- 没有会话列表端点；A1 草稿按会话 ID 查询，接管记录可提供会话 ID。
- 接管设置包含工作时间表与节假日，首版只编辑时区、手动离线、恢复策略与文案。

## Goals / Non-Goals

**Goals:**

- 一个“协作”页面覆盖 M4 的人工处理闭环。
- 复用现有页面模式与权限模型。

**Non-Goals:**

- 手动创建接管、工作时间表编辑器、Chatwoot team/assignee 映射。
- 实时刷新、批量操作、T3 交互。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 页面组织 | 多路由 / 单页分区 | **单页分区** | 各项数据量小；减少路由与上下文传递 |
| 草稿入口 | 接管行 / 会话 ID 输入 | **会话 ID 输入** | 无会话列表；输入最直接，接管行可作为后续优化 |
| 草稿编辑 | 只读确认 / 可修改 | **可修改后确认** | 后端 `ConfirmDraftRequest.content` 支持修改 |
| 审批拒绝原因 | 浏览器 prompt / 行内输入 | **行内输入** | 可测试、可校验、无阻塞对话框 |
| 设置范围 | 全量 / 基础字段 | **基础字段** | 工作时间表编辑器复杂；先满足离线/恢复主流程 |
| 离线过滤 | 客户端筛选 / 服务端 status | **服务端 status 参数** | 与接口一致 |

## Interfaces

- `GET /workspaces/{id}/handoffs` → `Handoff[]`
- `GET /workspaces/{id}/handoff-settings` / `PUT` → `HandoffSettings`
- `GET /workspaces/{id}/offline-messages?status=` → `OfflineMessage[]`
- `POST /offline-messages/{id}/claim|close`
- `GET /conversations/{id}/drafts` → `ReplyDraft[]`
- `POST /drafts/{id}/confirm` `{content?}` / `reject` `{reason}`
- `GET /workspaces/{id}/tool-approvals` → `ToolApproval[]`
- `POST /tools/executions/{id}/approve` `{note?}` / `reject` `{reason}`

## Failure Modes

- 404：资源不存在或跨租户。
- 403：权限不足。
- 409：草稿/审批已处理或状态冲突；刷新列表并提示。
- 设置参数错误：显示错误并保留输入。

## Risks / Trade-offs

- **无会话列表** → 草稿需粘贴会话 ID；后续可把接管行做成草稿入口。
- **设置首版不含工作时间表** → 离线判定仍由后端配置决定；页面只改主开关与文案。
- **行内拒绝原因** → 表格变高；可接受。

## Migration Plan

- 无数据迁移；新增 `/collaboration` 路由与导航项。
- 回滚：移除路由与导航项。

## Open Questions

- 是否把手动接管入口放到协作页；当前 Out of Scope，待确认运营流程。
