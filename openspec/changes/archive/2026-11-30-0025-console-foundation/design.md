# Design

## Context

- `web-console` 已有应用外壳、路由、权限守卫、QueryClient、错误边界、DataTable 与表单封装；`features/` 下只有 `auth/`。
- 后端租户/工作空间/成员 API 已存在并生成 TS 类型：
  - `GET/POST /tenants`、`GET/PATCH/DELETE /tenants/{id}`
  - `GET/POST /workspaces?tenant_id=`、`GET/PATCH/DELETE /workspaces/{id}`
  - `GET /workspaces/{id}/members`、`PATCH/DELETE /workspaces/{id}/members/{userId}`
- 三个列表端点返回完整数组，不带 cursor；`POST .../members` 需要 `user_id`，没有用户搜索端点。
- 平台管理员与租户管理员的权限范围不同：平台管理员可跨租户，租户管理员只能操作本租户。

## Goals / Non-Goals

**Goals:**

- 建立后续所有控制台模块可复用的页面模式。
- 让 M1 的租户/工作空间/成员能力可以从页面验证。
- 保持纯前端变更，不修改后端契约。

**Non-Goals:**

- 不实现渠道、Agent、知识库、工具、模型、Run、审计等页面。
- 不实现成员添加、用户搜索、游标分页。
- 不改动后端权限与数据模型。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 首切片范围 | 全模块 / 租户+工作空间+成员 | **租户+工作空间+成员** | 租户是其余模块的入口；页面模式可复用 |
| 列表分页 | 扩后端 cursor / 有界数组 / 前端切片 | **有界数组** | 首切片不拉后端；三类数据量小；避免前端 offset |
| 添加成员 | 手填 UUID / 新增用户查找 / 暂不做 | **暂不做** | 没有用户查找端点；手填 UUID 不可用；用户查找涉及权限设计 |
| 数据获取 | 自建 fetch / TanStack Query | **TanStack Query** | 已有 provider 与错误处理；mutation 后按 query key 失效 |
| 表单 | 受控 state / react-hook-form + zod | **现有表单封装** | 已支持服务端 `PARAM_INVALID` 字段映射 |
| 权限 | 仅隐藏入口 / 路由守卫 + 操作级判断 | **两者并用** | 隐藏不是授权；后端仍拒绝越权 |
| 平台管理员工作空间入口 | 自动选第一个租户 / 显式租户选择器 | **显式选择器** | 工作空间列表必须带 `tenant_id`，隐式选择易误操作 |
| 测试 | 纯 E2E / 组件 + E2E | **Vitest+MSW + Playwright** | 组件层覆盖状态与权限；E2E 覆盖主路径 |

### 页面结构

```text
/tenants
  +-- 列表（平台管理员：创建/删除；租户用户：只读本租户）
  +-- 详情/编辑
/workspaces
  +-- 平台管理员：租户选择器 -> 列表
  +-- 创建/详情/编辑/删除
  +-- /workspaces/{id}/members
        +-- 成员列表
        +-- 修改角色
        +-- 移除成员（二次确认）
```

### 数据与状态

- 查询 key 按资源与作用域区分：`["tenants"]`、`["workspaces", tenantId]`、`["members", workspaceId]`。
- 创建/编辑/删除成功后失效对应 key；失败保留表单输入并显示服务端错误。
- 列表直接渲染数组；不引入 `useCursorPagination`，也不做前端切片。
- 加载、空、错误状态由页面统一封装，后续模块复用。

## Risks / Trade-offs

- **有界列表未来增长** → 列表组件保留可替换的数据源边界；后端 cursor 改造后只替换 hook，不改页面结构。
- **没有添加成员** → 页面明确不显示“添加成员”入口，避免半成品；成员邀请单独立项。
- **平台管理员误操作跨租户** → 工作空间页面强制显式选择租户，页面标题显示当前租户。
- **权限只在 UI 判断** → 所有写操作仍依赖后端 403；UI 隐藏仅改善体验。
- **重复实现页面状态** → 首切片抽出共享的列表/表单/确认对话框封装，后续模块复用。

## Migration Plan

- 无数据迁移；用真实页面替换 `/tenants`、`/workspaces` 占位路由。
- 回滚：恢复占位路由即可；后端与数据不受影响。

## Open Questions

- 成员角色下拉的数据来源：现有成员列表返回角色名，但若需要完整角色目录，后续可加角色查询端点；本切片先使用现有角色名。
