# Tasks

## 1. 设计令牌与排版

- [x] 1.1 重写 `index.css` 颜色令牌：paper/surface/ink/muted/line/accent/attention/danger/success/info，并保留深色模式映射。
- [x] 1.2 引入字体栈与字号层级；数字使用 tabular numerals；验证中文回退与首屏加载。
- [x] 1.3 统一圆角、边框与间距；移除页面级重复阴影与多余卡片。

## 2. 状态组件

- [x] 2.1 新增 `StatusBadge`、`RunStateBadge`、`RiskBadge`、`DecisionBadge`，集中维护中文标签与语义色。
- [x] 2.2 替换工作台、运行、协作、工具、审计、知识库、模型、渠道页面的状态渲染；未知状态原样显示。
- [x] 2.3 风险等级与 Run 状态增加文字标签，确保不只依赖颜色。

## 3. 表格与状态页

- [x] 3.1 `DataTable` 增加紧凑行高、吸顶表头、骨架行、空态操作与忙状态标记。
- [x] 3.2 升级 `PageEmpty` / `PageError`：说明原因并提供创建/重试等下一步操作。
- [x] 3.3 逐页接入新的空态与错误态；列表失败不阻塞页面其他区域。

## 4. 壳层与可访问性

- [x] 4.1 侧栏在窄屏可折叠/抽屉化；主内容不产生页面级横向滚动。
- [x] 4.2 统一键盘焦点样式；对话框打开后焦点进入并可返回。
- [x] 4.3 非必要动画受 `prefers-reduced-motion` 控制。

## 5. 验收

- [x] 5.1 组件测试：状态映射、未知状态、空态操作、表格忙状态。
- [x] 5.2 Playwright：主要页面截图检查；窄屏导航与键盘焦点走查。
- [x] 5.3 更新事实源 §19 控制台视觉说明；`openspec validate --strict` 通过。
- [x] 5.4 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`。

## Workflow follow-up

- 归档后合并 `web-console` 增量。
- 依赖 `0037` 的导航结构；0038/0039/0041 接入本 change 的状态与表格组件。
