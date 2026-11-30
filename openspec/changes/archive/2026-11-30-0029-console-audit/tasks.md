# Tasks

## 1. 分页基础

- [x] 1.1 扩展 `useCursorPagination` 返回 `refetch` 与 `isFetching`；补充 hook 测试。验证：重试能触发新请求，游标推进不变。

## 2. 审计

- [x] 2.1 新增审计 API 与 hooks：`GET /audit-logs` 查询参数与类型。验证：MSW 覆盖成功、400、403 与参数编码。
- [x] 2.2 实现审计页面：过滤表单（action/decision/resourceType/actorId/start/end）与列表。验证：过滤、清空、空态测试通过。
- [x] 2.3 实现 cursor 分页：上一页/下一页、过滤变化重置。验证：两页数据不重复，过滤后回到第一页。
- [x] 2.4 实现行内 details 展开与 JSON 展示。验证：展开/收起测试通过。
- [x] 2.5 实现错误态与权限：可重试错误、`audit:read` 守卫。验证：错误与无权限测试通过。

## 3. 路由与验收

- [x] 3.1 替换 `/audit` 占位路由，保留权限守卫。验证：路由测试通过。
- [x] 3.2 新增 Playwright：登录 → 审计过滤/翻页。验证：`pnpm --filter web-console e2e` 通过。
- [x] 3.3 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。验证：全部通过。
- [x] 3.4 更新事实源 §19 控制台页面说明与 §20.4 变更清单。验证：文档与 change 名一致，`openspec validate --strict` 通过。

## Workflow follow-up

- 归档后把新增需求合并到 `web-console` 主规格。
