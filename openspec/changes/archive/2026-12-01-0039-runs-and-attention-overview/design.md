# Design

## Context

- `GET /workspaces/{id}/agent-runs` 已支持 `state`、`conversation_id`、`limit` 与 cursor；返回 `createdAt`、`startedAt`、`finishedAt`。
- 工作台已有渠道、Agent、知识库、工具、接管、离线、审批与 Run 查询 hooks。
- `0038` 新增工作空间级草稿列表；本 change 直接复用它显示“待确认草稿”。

## Goals / Non-Goals

**Goals:**

- 运行页不再依赖 UUID 才能使用。
- 工作台从“库存统计”变为“待办优先”。

**Non-Goals:**

- 不新增后端过滤参数（时间范围、Agent 过滤）——现有端点不支持，留给后续聚合端点。
- 不做实时刷新、图表或趋势分析（M6）。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| Run 列表数据 | 新端点 / 复用 0032 | **复用** | 已有 cursor 与状态过滤 |
| 分页 | 前端全量 / cursor | **cursor** | 事实源要求 |
| 详情呈现 | 独立路由 / 抽屉 | **独立路由** | 可分享、Trace 内容多 |
| 工作台排序 | 实体优先 / 待办优先 | **待办优先** | 面向客服主管 |
| 耗时 | 后端字段 / 前端计算 | **前端由 startedAt/finishedAt 计算** | 避免改合约 |

### Run 列表

- 列：状态（中文）、Agent 名称、会话（截断 + 复制）、开始时间、耗时、token、操作。
- 过滤：状态（全部/排队/运行中/成功/失败/取消/被替代）。
- 分页：`useCursorPagination`；空态与错误复用 `PageEmpty` / `PageError`。
- 详情：保留 `/runs/:runId`，列表行跳转；返回时通过 URL 保留筛选。

### 工作台

```text
待办（优先）
  待接管 12 | 待确认草稿 8 | 待审批 3 | 离线 5 | 失败 Run 2
最近运行（状态/时间/Agent）
实体数量（渠道/Agent/知识库/工具，次级）
```

- 待办块使用 `0038` 的查询；失败 Run 用 `state=failed`。
- 每块独立加载/错误，不阻塞其他块。
- 运营指标仍明确未启用（M6）。

## Risks / Trade-offs

- **列表缺少时间/Agent 过滤**：首版只按状态过滤，可能不足以支撑大量 Run；后续加后端参数。
- **多个请求**：工作台并行请求，首版可接受。
- **状态中文映射遗漏**：集中到状态组件，避免各页面重复。
