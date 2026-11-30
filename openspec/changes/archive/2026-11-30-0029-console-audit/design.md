# Design

## Context

- `GET /audit-logs` 已实现：`audit:read`、cursor + limit、`created_at DESC, id DESC` 排序、action/decision/resourceType/actorId/start/end 过滤；返回 `{items, next_cursor}`。
- 前端已有 `useCursorPagination`，但未返回 `refetch`，错误态无法重试。
- 审计页面是首个真正使用 cursor 分页的业务页面。

## Goals / Non-Goals

**Goals:**

- 提供可用的审计查询、过滤、分页与详情。
- 让 `useCursorPagination` 支持错误重试。

**Non-Goals:**

- 导出、写入、实时刷新、图表。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 分页实现 | 自建 cursor state / 复用 hook | **复用 `useCursorPagination`** | 已有实现与测试；补 refetch 即可 |
| 过滤变更重置游标 | 手动 reset / key 重挂载 | **过滤条件作为 key 重挂载表格** | 不修改 hook 的游标栈语义；最简单 |
| 详情展示 | 跳转详情页 / 行内展开 | **行内展开** | 记录字段少；避免额外路由 |
| 时间输入 | 文本 ISO / datetime-local | **datetime-local** | 浏览器原生控件；后端接受无时区 ISO |
| 查询参数 | 手拼 / URLSearchParams | **URLSearchParams** | 自动编码，避免注入 |

## Interfaces

`GET /audit-logs?limit=20&cursor=...&action=...&decision=allow|deny&resourceType=...&actorId=...&start=...&end=...`

返回 `data: { items: AuditLog[], next_cursor: string|null }`。

## Failure Modes

- 400 非法 cursor：显示参数错误。
- 403：显示无权限。
- 网络/5xx：显示可重试错误，保留过滤条件。

## Risks / Trade-offs

- **过滤条件变化重挂载** → 会丢失展开状态；可接受。
- **时间范围时区** → datetime-local 无时区，后端按 UTC 处理；页面标注 UTC。
- **details 含敏感字段** → 后端写入侧已脱敏；页面只展示返回内容。

## Migration Plan

- 无数据迁移；替换 `/audit` 占位路由。
- 回滚：恢复占位路由。

## Open Questions

- 无阻塞性问题。
