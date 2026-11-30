# Tasks

## 1. 模型

- [x] 1.1 新增模型 API 与 hooks：供应商/配置列表与创建。验证：MSW 覆盖成功、403、409 与 mutation 失效。
- [x] 1.2 实现模型页面：供应商列表/创建、凭证掩码、配置列表/创建。验证：列表、创建、名称冲突、非法供应商测试通过。
- [x] 1.3 按 `model:manage` 控制创建入口；非平台用户不渲染页面。验证：权限测试通过。

## 2. 运行

- [x] 2.1 新增 Run API 与 hooks：详情、Trace、取消。验证：MSW 覆盖成功、404、403 与取消后失效。
- [x] 2.2 实现 Run 查询页：Run ID 输入与跳转；`/runs/:runId` 详情页。验证：查询与未找到测试通过。
- [x] 2.3 实现 Trace 分段展示：webhook、message、processing、conversation、run、modelCalls、retrieval、tools、delivery。验证：完整与缺失分段测试通过。
- [x] 2.4 实现 Run 取消：仅 queued/running 显示入口，确认对话框，成功后刷新。验证：取消、取消确认、终态隐藏测试通过。
- [x] 2.5 按 `run:cancel` 控制取消入口；403 显示错误。验证：权限测试通过。

## 3. 路由与验收

- [x] 3.1 替换 `/models`、`/runs` 占位路由并新增 `/runs/:runId`，保留权限守卫。验证：路由测试通过。
- [x] 3.2 新增 Playwright：登录 → 模型创建 → Run 查询/取消。验证：`pnpm --filter web-console e2e` 通过。
- [x] 3.3 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。验证：全部通过。
- [x] 3.4 更新事实源 §19 控制台页面说明与 §20.4 变更清单。验证：文档与 change 名一致，`openspec validate --strict` 通过。

## Workflow follow-up

- 归档后把新增需求合并到 `web-console` 主规格。
- Run 列表与草稿确认待后端端点/自治页面补齐后另立变更。
