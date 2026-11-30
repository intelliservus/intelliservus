# Design

## Context

- 模型 API 为平台级：`GET/POST /model-providers`、`GET/POST /model-configs`；仅平台管理员持有 `model:read/manage`。
- Run API：`GET /agent-runs/{id}`、`GET /agent-runs/{id}/trace`、`POST /agent-runs/{id}/cancel`；没有 Run 列表端点。
- Trace 各段为 object/array，字段由后端决定；前端只做通用展示。

## Goals / Non-Goals

**Goals:**

- 平台管理员从页面管理模型供应商与配置。
- 按 Run ID 查看详情、全链路 Trace，并取消在途 Run。

**Non-Goals:**

- Run 列表、草稿确认/拒绝、实时刷新。
- 模型编辑/删除。
- Trace 图形化。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| Run 入口 | 列表 / 按 ID 查询 | **按 ID 查询** | 后端无列表端点；不伪造能力 |
| Trace 展示 | 自定义图 / 分段卡片 | **分段卡片** | 数据字段不固定；通用 key-value 安全 |
| Trace 字段渲染 | 固定列 / 递归 JSON | **一层 key-value；数组逐项渲染** | 覆盖已知结构，避免过度假设 |
| 取消入口 | 所有状态 / 仅非终态 | **仅 queued/running** | 与后端语义一致 |
| 模型页面权限 | 任何登录用户 / 平台管理员 | **平台管理员** | 权限模型已定 |
| 创建表单 | 弹窗 / 行内 Card | **行内 Card** | 与现有页面一致 |

## Interfaces

- `GET /model-providers` → `ModelProvider[]`
- `POST /model-providers` `{name,kind,baseUrl,apiKey}`
- `GET /model-configs` → `ModelConfigEntry[]`
- `POST /model-configs` `{name,providerId,modelName,temperature,maxTokens}`
- `GET /agent-runs/{id}` → `AgentRun`
- `GET /agent-runs/{id}/trace` → `AgentRunTrace`
- `POST /agent-runs/{id}/cancel` → 204

## Failure Modes

- 模型接口 403：显示无权限；非平台用户不渲染页面。
- Run 404：显示未找到。
- 取消 409：Run 已终态，刷新详情并提示。
- Trace 缺失段：显示“无记录”。

## Risks / Trade-offs

- **无 Run 列表** → 用户需粘贴 Run ID；后端补列表端点后再加导航。
- **Trace 字段不稳定** → 通用渲染可能不如定制视图直观；后续可针对固定字段优化。
- **取消竞态** → 后端 CAS 保证；前端以刷新结果为准。

## Migration Plan

- 无数据迁移；替换 `/models`、`/runs` 占位路由，新增 `/runs/:runId`。
- 回滚：恢复占位路由。

## Open Questions

- 无阻塞性问题。
