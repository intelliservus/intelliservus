# Proposal

## Why

`0025-console-foundation` 已交付登录后的租户、工作空间与成员页面，但渠道与 Agent 仍是占位页。M1 的渠道映射、Agent 草稿/版本/发布/回滚只能通过 API 验证，无法从控制台完成配置与演示。本变更沿用 `0025` 的页面模式，交付渠道与 Agent 两个模块。

## What Changes

- 新增共享工作空间选择器：平台管理员先选租户再选工作空间；租户管理员从本租户工作空间中选择。
- 渠道页面：展示 Chatwoot 映射状态、渠道列表；支持登记已有 Channel（register）与自动开通（provision）；支持修改显示名/状态、绑定默认 Agent。
- Agent 页面：展示 Agent 列表与状态；创建 Agent；编辑草稿（指令、SOP、模型参数、自治等级、接管策略）；查看版本历史、创建版本、发布与回滚。
- 权限感知：`channel:read/manage`、`agent:read/manage`；危险操作二次确认。
- Vitest + MSW 页面测试与 Playwright 渠道/Agent 主路径。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `web-console`: 增加工作空间上下文选择、渠道管理页面、Agent 管理与版本发布页面。

> 依赖：`0025-console-foundation` 必须先归档，`web-console` 主规格才存在；`0026` 的增量以 ADDED Requirements 追加。

## Impact

- 代码：`apps/web-console/src/features/channels/`、`features/agents/`、共享 `workspace-picker` 与表单封装。
- 接口：仅消费既有 `/api/v1` 渠道与 Agent 端点，不新增后端接口。
- 依赖：复用 `0025` 的 `ApiProvider`、页面状态、确认对话框、TanStack Query 与生成类型。
- 数据：无后端数据模型变更。

## Out of Scope

- Agent 的知识库版本与工具版本绑定：后端 DTO 支持，但 OpenAPI 未暴露 `knowledge_base_version_id` / `tool_version_ids`，需先补契约。
- Agent 评测、Run 详情、Trace 页面。
- 渠道删除（后端只支持停用）、批量操作、实时同步。
- cursor 分页：渠道与 Agent 列表仍消费现有数组接口。

## Acceptance

- 平台管理员可选择租户与工作空间，租户管理员可选择本租户工作空间。
- 渠道页面可登记/开通渠道、查看映射状态、修改显示名与状态、绑定已发布 Agent。
- Agent 页面可创建 Agent、编辑草稿、创建版本、发布与回滚。
- 无权限角色看不到写操作；直接访问受限页面不渲染业务内容。
- Playwright 覆盖「登录 → 渠道」与「登录 → Agent → 版本发布」主路径。
