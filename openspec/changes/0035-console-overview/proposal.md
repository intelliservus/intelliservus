# Proposal

## Why

`/overview` 是登录后的默认落地页，但仍是占位页。平台/租户管理员无法一眼看到工作空间的渠道、Agent、知识库、工具、待处理协作与最近运行，只能逐模块进入。

## What Changes

- 工作台页面：工作空间选择器 + 关键计数卡片 + 最近运行 + 待处理协作摘要 + 快捷入口。
- 数据复用现有列表端点与 `0032` 新增的 Run 列表；不新增后端聚合端点。
- 平台管理员额外显示租户/工作空间数量；租户管理员显示本租户范围。
- 明确标注“用量/成本/解决率”属于 M6，暂不展示。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `web-console`: 增加工作台概览页面。

## Impact

- 代码：`apps/web-console/src/features/overview/`。
- 接口：复用 `GET /workspaces/{id}/agent-runs`（`0032`）、现有各列表端点。
- 依赖：`0032-runtime-query-endpoints`。
- 数据：无后端变更。

## Out of Scope

- 运营指标（解决率、用量、成本）：待 M6 `0020`。
- 图表、时间序列、导出。
- 跨工作空间实时聚合。
- 告警与通知中心。

## Acceptance

- 选择工作空间后显示渠道、Agent、知识库、工具、待接管、离线留言、待审批、最近运行计数/列表。
- 平台管理员可看到租户/工作空间数量；租户管理员只看到本租户。
- 空态与部分接口失败不阻塞其他卡片。
- 快捷入口可跳转到对应模块。
- Playwright 覆盖登录后工作台展示。
