# Tasks

## 1. 页面骨架

- [x] 1.1 新增 OverviewPage：`WorkspacePicker`、页面标题、平台/租户范围分支。验证：未选工作空间不查询工作空间数据。
- [x] 1.2 平台管理员显示租户与工作空间数量；租户管理员只显示本租户。验证：两种角色测试通过。

## 2. 数据卡片

- [x] 2.1 资源计数：渠道、Agent、知识库、工具。验证：计数、空态与局部错误测试通过。
- [x] 2.2 待处理计数：接管、离线留言、待审批工具。验证：计数与空态测试通过。
- [x] 2.3 最近运行：调用 `GET /workspaces/{id}/agent-runs` 第一页，显示状态与时间并链接详情。验证：列表、空态、错误测试通过。
- [x] 2.4 快捷入口与运营指标未启用提示。验证：链接跳转与提示测试通过。

## 3. 验收

- [x] 3.1 新增 Playwright：登录 → 工作台展示计数与最近运行。验证：`pnpm --filter web-console e2e` 通过。
- [x] 3.2 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。验证：全部通过。
- [x] 3.3 更新事实源 §19 控制台说明与 §20.4 变更清单。验证：`openspec validate --strict` 通过。

## Workflow follow-up

- 归档后把新增需求合并到 `web-console` 主规格。
- M6 `0020` 交付后，用运营聚合端点替代前端计数。
