# Proposal

## Why

M0–M4 的 32 项退出标准已全部完成，服务端能力（租户、渠道、Agent、知识库、工具、Run、接管、审计等）均有 API 与测试；但 `web-console` 除登录页外，12 个模块全部是 `ModulePlaceholder`，无法从页面进行 M0–M4 的功能验证。`0002`/`0003` 曾约定「首个包含控制台业务页面的变更」承接 `web-console` 能力与页面交付，该变更一直未创建。

本变更作为控制台页面的第一个垂直切片，建立可复用的页面模式，并交付租户/工作空间/成员管理页面。它是后续渠道、Agent、知识库、工具、Run、审计等页面的基础。

## What Changes

- 建立 `web-console` 业务页面模式：路由页、列表页（消费现有数组接口 + 筛选 + 空态/错误态）、表单页、详情页、权限感知操作与危险操作确认。
- 实现租户管理页面：列表、创建、详情、编辑、删除。
- 实现工作空间管理页面：列表、创建、详情、编辑、删除。
- 实现成员管理：成员列表、修改角色、移除成员。
- 全部对接既有 `/api/v1` 契约，使用生成的 TS 类型；不在前端持久化 token 或密钥。
- 增加 Vitest + MSW 页面测试与 Playwright 页面级验收（登录 → 租户/工作空间/成员操作）。

## Capabilities

### New Capabilities

- `web-console`: 管理控制台的页面行为、权限感知交互、列表/表单/详情模式，以及租户与工作空间管理的用户可见契约。

### Modified Capabilities

（无。后端 API 与权限模型不变。）

## Impact

- 代码：`apps/web-console/src/features/tenants/`、`features/workspaces/`、`features/members/`，以及共享的页面/表格/表单封装；`app/modules.ts` 与 `app/layout.tsx` 保持现有导航注册方式。
- 接口：仅消费既有 `/api/v1`，不新增或修改后端端点。
- 依赖：复用现有 React 19、React Router、TanStack Query、shadcn/ui、`components/data-table`、`components/form`；不引入重型 UI 框架。
- 权限：沿用后端 `tenant:read/manage`、`workspace:read/manage`、`member:manage`；隐藏操作不构成授权。

## Out of Scope

- 渠道、Agent、知识库、工具、模型、评测、运营、审计、运行/Trace 页面：按模块拆分为后续控制台变更。
- 添加成员：`POST /workspaces/{id}/members` 需要 `user_id`，而后端没有用户搜索/查找端点；成员邀请与用户查找单独立项。
- cursor 分页：`GET /tenants`、`GET /workspaces`、`GET /workspaces/{id}/members` 目前返回完整数组；首切片按有界列表消费，游标分页随后端改造另行立项。
- 视觉改版、设计系统重构、响应式大改：先复用现有 shadcn/ui 与布局。
- 后端 API、权限模型、数据模型变更。
- 实时更新、导出、批量操作。

## Acceptance

- 平台管理员可在页面完成租户的创建、查看、编辑、删除。
- 租户管理员可在页面完成工作空间的创建、查看、编辑、删除，以及成员角色修改与移除。
- 无权限角色看不到对应操作，直接访问受限页面不渲染业务内容。
- 列表正确展示现有接口返回的数据，筛选、空态与错误态可用。
- Playwright 覆盖「登录 → 租户/工作空间/成员」主路径；现有登录 E2E 不回归。
