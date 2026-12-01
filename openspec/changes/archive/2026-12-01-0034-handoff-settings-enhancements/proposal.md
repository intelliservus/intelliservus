# Proposal

## Why

`0031` 的协作页面只覆盖了接管设置的基础字段，工作时间表/节假日、Chatwoot team/assignee 映射和手动创建接管仍未进入控制台。这些能力后端已支持，但运营无法从页面配置；离线判定与手工接管因此只能依赖 API。

## What Changes

- 协作设置扩展：
  - 7 天工作时间表编辑（每天多个起止时间段）。
  - 节假日日期列表编辑。
  - Chatwoot team/assignee ID 配置。
- 手动接管：按会话 ID 创建接管，填写原因，成功后刷新接管记录。
- 保存时提交 `weekly_hours`、`holidays`、`chatwoot_team_id`、`chatwoot_assignee_id`。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `web-console`: 协作页面增加完整接管设置与手动接管。

## Impact

- 代码：`apps/web-console/src/features/collaboration/`。
- 接口：扩展 `PUT /workspaces/{id}/handoff-settings` 请求字段；消费 `POST /conversations/{id}/handoff`。
- 依赖：`0031-console-handoff-autonomy`。
- 数据：无后端变更。

## Out of Scope

- 从 Chatwoot 拉取 team/assignee 列表（无端点），只接受 ID。
- 节假日自动同步、批量导入。
- 排班与客服在线状态（presence）。

## Acceptance

- 可编辑 7 天工作时间段与节假日并保存。
- 可配置 Chatwoot team/assignee ID。
- 可按会话 ID 手动创建接管，成功后接管列表刷新。
- 无 `handoff:manage` 只读；保存失败保留输入。
- Playwright 覆盖「设置工作时间 → 手动接管」主路径。
