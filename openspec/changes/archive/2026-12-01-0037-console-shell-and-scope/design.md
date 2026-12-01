# Design

## Context

- 导航定义在 `app/layout.tsx`，模块元数据在 `app/modules.ts`，两者不共享分组或权限过滤。
- 各业务页面用本地 `useState` 保存 `workspaceId`，每次进入都要重新选择。
- 路由是扁平的 `/channels`、`/agents` 等；改造成路径前缀会波及全部链接与 E2E。

## Goals / Non-Goals

**Goals:**

- 用最小路由改动实现可分享、可刷新还原的全局范围。
- 导航按权限过滤，并按角色给出默认落地页。
- 页面不再重复渲染范围选择器。

**Non-Goals:**

- 不引入新的全局状态库；不持久化业务数据到 localStorage。
- 不做移动端导航重构（见 `0040`）。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 范围载体 | 路径前缀 / 查询参数 | **查询参数 `tenant` / `workspace`** | 不破坏现有路由与 E2E；分享与刷新天然可用 |
| 范围状态 | 页面本地 / 壳层 Provider | **壳层 Provider** | 单一来源，页面只读 |
| 导航分组 | 后端返回 / 前端元数据 | **前端 `modules.ts` 增加 `group`** | 模块注册已在前端；权限仍以后端为准 |
| 默认落地 | 固定 `/overview` / 按权限推导 | **按权限推导** | 不同角色主路径不同 |
| 旧链接 | 强制带参 / 兼容 | **兼容**：无参时显示范围选择 | 避免破坏书签 |

### 范围解析

```text
URL ?tenant=t1&workspace=w1
  -> ScopeProvider 解析
  -> 平台：校验 tenant 属于租户列表，workspace 属于该租户
  -> 租户：忽略 tenant，只用本租户；workspace 不属于本租户则报错
  -> 无 workspace：页面渲染 ScopeRequired，不发起业务请求
```

范围切换通过 `setSearchParams` 更新 URL；导航链接保留当前 `search`。后端仍对每次请求做授权，前端范围只用于导航与请求参数。

### 导航与默认页

`AppModule` 增加 `group: 'operations' | 'configuration' | 'governance' | 'platform'`。`layout.tsx` 按 `session.permissions` 过滤模块并按组渲染。默认落地由一个纯函数根据 scope 与权限计算，`/` 的 index redirect 使用它。

## Risks / Trade-offs

- **查询参数会被手工篡改**：只影响前端选择，后端 403/404 仍兜底。
- **页面改造面较大**：先替换范围选择，再逐页删除本地状态；用 E2E 覆盖主要路径。
- **角色判定依赖权限组合**：权限变化时默认页可能变化；以权限为准，不引入硬编码角色名。
