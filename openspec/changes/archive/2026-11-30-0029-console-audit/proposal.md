# Proposal

## Why

`0028` 已完成模型与运行页面，审计仍是占位页。`GET /audit-logs` 已支持 `audit:read`、cursor + limit 与常用过滤，但控制台无法查看管理操作与安全拒绝记录，也无法按操作者、动作或时间范围排障。

## What Changes

- 审计页面：按 action、decision、resourceType、actorId 与时间范围过滤。
- cursor + limit 分页（沿用 `useCursorPagination`），上一页/下一页。
- 列表展示时间、操作者、动作、资源、决定与详情摘要；详情可展开查看 JSON。
- 权限感知：`audit:read`；跨租户由后端 RLS 保证。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `web-console`: 增加审计日志查询页面。

## Impact

- 代码：`apps/web-console/src/features/audit/`、`components/data-table/use-cursor-pagination.ts`（补 `refetch`）。
- 接口：消费既有 `GET /audit-logs`。
- 依赖：复用页面状态、DataTable 与生成类型。
- 数据：无后端变更。

## Out of Scope

- 审计导出与下载。
- 审计写入/修改（接口本身只读）。
- 实时刷新与图表统计。

## Acceptance

- 可按 action、decision、resourceType、actorId 与时间范围过滤。
- 列表使用 cursor + limit，翻页正确，空态与错误态可用。
- 可查看单条审计的 details。
- 无 `audit:read` 不渲染页面；后端 403 显示错误。
- Playwright 覆盖「登录 → 审计过滤/翻页」主路径。
