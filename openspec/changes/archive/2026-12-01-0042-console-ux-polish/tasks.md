# Tasks

## 1. 范围与导航

- [x] 1.1 新增 `ScopeBreadcrumb`：面包屑式「租户 > 工作空间」按钮 + 弹出面板，沿用 `setScope`；租户管理员只显示空间。
- [x] 1.2 切换范围时显示「正在切换…」与页面局部 loading；`PageHeader` 增加当前范围文本。
- [x] 1.3 新增 `ModuleIcon` 内联 SVG 图标集，导航展开态显示图标 + 文本，折叠态显示图标 + tooltip。
- [x] 1.4 `AppModule` 增加 `hidden`；隐藏评测/运营入口但保留路由；重命名 AI 智能体、AI 待办、Chatwoot 接入。

## 2. 工作台

- [x] 2.1 改为「今日待办 → AI 运行概览 → 资源」三层结构，待办保持最高视觉权重。
- [x] 2.2 新增 AI 运行概览：运行数、成功、失败、平均耗时（基于现有列表数据）。
- [x] 2.3 最近运行改为紧凑表格（状态、智能体、相对时间、耗时、查看），保留空态。
- [x] 2.4 移除与导航重复的快捷入口；保留 M6 运营指标未启用提示。

## 3. 时间与空态

- [x] 3.1 新增 `RelativeTime` 组件（`Intl.RelativeTimeFormat('zh-CN')` + 完整时间 tooltip）。
- [x] 3.2 替换工作台、待办中心、运行列表、审计列表中的时间渲染。
- [x] 3.3 为运行、待办、渠道、AI 智能体列表补充空态主操作（连接 Chatwoot、创建智能体、查看运行）。

## 4. 验收

- [x] 4.1 组件测试：范围面包屑、导航折叠/隐藏/术语、工作台层级、相对时间与空态。
- [x] 4.2 Playwright：范围切换反馈、折叠导航、工作台待办跳转、运行表时间显示；同步更新受影响的导航选择器。
- [x] 4.3 更新事实源 §19 控制台说明；`openspec validate --strict` 通过。
- [x] 4.4 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。

## Workflow follow-up

- 归档后合并 `web-console` 增量。
- P1（筛选、抽屉表单、待办保存视图）另立 change。
