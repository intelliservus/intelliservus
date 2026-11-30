# Design

## Context

- `GET/PUT /workspaces/{id}/handoff-settings` 已支持 `weekly_hours`（`mon`–`sun` → `[[start,end]]`）、`holidays`、`chatwoot_team_id`、`chatwoot_assignee_id`。
- `POST /conversations/{id}/handoff` 接受 `reason` 与可选 `summary`。
- `0031` 的 SettingsForm 只编辑时区、手动离线、恢复策略与文案。

## Goals / Non-Goals

**Goals:**

- 在设置页完整编辑工作时间、节假日与 Chatwoot 映射。
- 提供手动接管入口。

**Non-Goals:**

- 拉取 Chatwoot team/assignee 列表。
- 排班、presence、批量导入。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 工作时间编辑 | 自由 JSON / 结构化行 | **每天时间段行** | 可校验、易用 |
| 时间无效 | 提交后报错 / 前端校验 | **前端校验** | 减少无效请求 |
| 节假日 | 文本域 / 日期列表 | **日期列表增删** | 避免格式歧义 |
| Chatwoot 映射 | 下拉 / 文本 ID | **文本 ID** | 无查询端点 |
| 手动接管 summary | JSON 输入 / 省略 | **省略** | 首版只要求原因；summary 后续可加 |
| 接管成功 | 仅提示 / 刷新列表 | **刷新列表** | 即时反馈 |

## Interfaces

`PUT /workspaces/{id}/handoff-settings` 扩展请求：

```json
{
  "timezone": "Asia/Shanghai",
  "weekly_hours": { "mon": [["09:00", "18:00"]], "sat": [] },
  "holidays": ["2026-01-01"],
  "offline_message": "...",
  "expected_reply": "...",
  "manual_offline": false,
  "recovery_strategy": "resume_ai",
  "chatwoot_team_id": "1",
  "chatwoot_assignee_id": "2"
}
```

`POST /conversations/{id}/handoff` `{ "reason": "..." }`

## Failure Modes

- 时间格式非法：前端阻止提交。
- 404：会话不存在或越权。
- 409：已有接管或状态冲突，刷新列表。

## Risks / Trade-offs

- **7 天 × 多时间段表单较长** → 分区展示；可折叠后续再优化。
- **不接受任意 summary** → 运营无法填写结构化摘要；后续补。
- **team/assignee 手填** → 容易输错；后端校验兜底。

## Migration Plan

- 仅前端页面扩展；无数据迁移。
- 回滚：恢复 `0031` 的基础设置表单。

## Open Questions

- 是否需要把 summary 作为 JSON 文本域；当前不做。
