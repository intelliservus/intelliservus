# Proposal

## Why

`0014` 已让 AI 在 A1/A2 下发送，但缺少接管与离线能力：没有 `handoffs` 记录、没有 Chatwoot 状态/标签同步、没有工作时间与离线留言队列，客户在离线时段或请求人工时只能得到 AI 回复。M4 的 AC-HO-01/02 需要在本变更收口。

## What Changes

- 接管触发：确定性规则（检索无依据、工具连续失败、身份不足、高风险工具被拒、客户明确要求转人工）与手动 API；触发后会话进入 `pending_handoff`，取消未完成 Run 并创建 Handoff。
- Chatwoot 同步：`ai-handoff` 标签、会话 `open`、摘要 private note；Workspace 配置了团队/客服 ID 时才分配；失败保留 `pending_handoff` 并由 outbox 重试。
- 反向同步：Webhook 中人工分配 → `human_processing`（AI 静默）；会话 resolved/closed → 按恢复策略进入 `human_closed`/`resolved`/`closed`。
- 工作时间与离线：Workspace 配置时区、每周工作时间、节假日、离线提示与恢复策略；离线时明确告知并记录离线留言，进入待处理队列。
- 离线留言：`offline_messages` 保存联系方式、问题与上下文，提供列表/认领/关闭 API，30 天保留。
- 恢复策略：`resume_ai` 或 `stay_silent`（默认），在下一次客户消息或会话结束时执行。
- 发送门禁：`pending_handoff`/`awaiting_human`/`human_processing` 下禁止 AI 公开回复（复用 0014 门禁并补测试）。

## Capabilities

### New Capabilities

- `handoff`：接管记录、规则与手动触发、Chatwoot 同步、反向状态同步、工作时间/离线判定、离线留言队列与恢复策略。

### Modified Capabilities

- `agent-runtime`：Run 完成后按确定性规则触发接管，替代生成草稿；接管状态下不发送。
- `channel-mapping`：接管同步（标签、状态、摘要、可选分配）。
- `support-adapter`：会话分配/关闭事件用于反向同步与恢复策略。

## Impact

- **代码**：新增 `modules/handoff/`；`agent_runtime` 增加规则评估与接管调用；`channel_mapping` 增加同步动作；`support_adapter` 增加会话事件反向同步；worker 注册 `handoff.sync`。
- **数据**：`support.handoffs`、`support.offline_messages`、`tenant.workspace_handoff_settings`、`conversations.handoff_status`。
- **配置**：时区/周排班/节假日/离线提示/恢复策略/团队与客服 ID。
- **接口**：接管触发/查询、工作时间配置、离线留言列表/认领/关闭；OpenAPI 与错误码同步。
- **文档**：事实源 §4.1、§10、§12.3/§12.4、§19 M4、§20.9。
- **前置依赖**：`0014`（发送门禁与草稿）、`0005`（Chatwoot 发送通道）。
- **后续依赖**：`0016` 补 fencing 与 INV-02/03；在线状态/排班更细粒度留给后续。

## Out of Scope

- **不做客服在线状态/presence**：按工作时间配置判定离线，另提供手动离线开关。
- **不做模型自评接管**：触发只用确定性规则与显式请求。
- **不做工单系统的外部集成**：离线队列在平台内，导出/对接留给后续。
- **不做接管摘要的模型生成**：使用确定性模板汇总 Run 数据。
- **不做控制台页面**：延续 API-only 节奏。
