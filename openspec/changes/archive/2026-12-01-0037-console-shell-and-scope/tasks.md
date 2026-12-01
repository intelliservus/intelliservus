# Tasks

## 1. 范围上下文

- [x] 1.1 新增 `ScopeProvider` 与 `useScope`：从 URL 的 `tenant` / `workspace` 解析范围，校验租户与工作空间归属，暴露 `setScope` 与无效状态。
- [x] 1.2 在壳层 header 增加范围切换器：平台管理员显示租户 + 工作空间，租户管理员只显示工作空间；切换时更新 URL 并保留当前页面。
- [x] 1.3 增加范围缺失/无效页面，确保未确定工作空间时不发起依赖范围的请求。

## 2. 导航与落地页

- [x] 2.1 为 `AppModule` 增加 `group`，把导航渲染为「运营 / 配置 / 治理 / 平台」四组。
- [x] 2.2 导航按 `session.permissions` 过滤；无权限模块不渲染入口，直接访问由现有守卫拦截。
- [x] 2.3 新增默认落地页计算函数并在 `/` 使用；平台超管优先租户，AI 运营优先 Agent，客服主管优先待办/工作台。

## 3. 页面头部

- [x] 3.1 新增 `PageHeader`（面包屑、标题、范围、主操作）与详情页返回路径。
- [x] 3.2 工作台、渠道、Agent、知识库、工具、身份、协作页面移除本地 `WorkspacePicker`，改为读取 `useScope`。
- [x] 3.3 详情页（Agent、Run、知识库、工具）进入时保留范围，返回列表不丢失上下文。

## 4. 测试与验收

- [x] 4.1 组件测试：范围解析、平台/租户切换、URL 还原、权限过滤后的导航与默认页。
- [x] 4.2 Playwright：登录 → 切换租户/工作空间 → 跳页与刷新仍保持范围；无权限角色看不到对应导航。
- [x] 4.3 更新事实源 §19 控制台说明；`openspec validate --strict` 通过。
- [x] 4.4 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。

## Workflow follow-up

- 归档后把增量合并到 `web-console` 主规格。
- `0038`–`0041` 均依赖本 change 的范围上下文与导航结构。
