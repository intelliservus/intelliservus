# Change: 可观测与运维手册

## Why

M2 退出标准 AC-OBS-01 要求任取一条回复可还原 Webhook→Run→模型→检索→工具→发送全链路。事实源 §4.3 已列出 `GET /agent-runs/{id}/trace`，§13.1 定义了 trace 关联模型，但当前只有 `GET /agent-runs/{id}`，没有聚合读模型；运行、模型用量、工具执行、回复草稿各自留痕，无法一次还原。

本变更先交付 Run 全链路 Trace 端点与测试，关闭 AC-OBS-01；指标、告警与运维手册按 M7 计划在本变更后续任务完成。

## What Changes

- 新增 `GET /agent-runs/{id}/trace`，聚合 Webhook 投递、标准事件、消息处理、会话、Run、模型调用、检索、工具执行与发送结果。
- 新增 `GET /audit-logs`，按 cursor + limit 查询审计记录，支持 action、decision、resourceType、actorId 与时间范围过滤。
- 为发送结果补充 `reply_drafts.outbound_message_id`，使发送段可定位到 `support.messages`。
- 为 `agent.run.requested` outbox 事件的消息关联建立索引，并为审计查询建立 `(created_at, id)` 索引。
- 回写事实源 §4.3、§12.3、§13.1、§19 M2 与 OpenAPI。

## Impact

- 受影响能力：`observability`（`agent-runtime` 读模型）
- 受影响数据：`agent.reply_drafts` 增加 `outbound_message_id`；`integration.outbox_events` 与 `audit.audit_logs` 增加索引
- 受影响接口：新增 `GET /agent-runs/{id}/trace`、`GET /audit-logs`
- 前置依赖：`0007`、`0009`、`0011`、`0014`
- 后续依赖：M7 指标、告警与 Runbook

## Out of Scope

- Langfuse / OpenTelemetry 后端接入与指标看板：M7 任务。
- 前端运行详情页：控制台页面另行立项。
- 跨 Run 的全局检索与导出：只提供单 Run 聚合。

## Acceptance

- AC-OBS-01：任取一条成功回复的 Run，Trace 返回 Webhook→Run→模型→检索→工具→发送各段标识；跨租户访问返回 404。
- 无对应记录的段返回 `null` 或空数组，不报错。
- `GET /audit-logs` 使用 cursor + limit，跨租户不可见，支持常用过滤且不泄露其他租户记录。
