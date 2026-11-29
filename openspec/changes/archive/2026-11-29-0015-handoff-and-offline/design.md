# Design

## Context

`0014` 已建立会话 `ai_status`/`state_version` 与发送门禁，但没有任何 handoff 记录、Chatwoot 状态同步、工作时间或离线队列；`support_adapter` 只把非消息事件标记 published，不处理 assignee/状态变化；`conversations` 缺 `handoff_status`。M4 的 AC-HO-01/02 需要这些能力。

## Goals / Non-Goals

**Goals:**

- 确定性规则与手动 API 触发接管，接管后 AI 100% 静默。
- Chatwoot 标签/状态/摘要同步可重试，失败保留 `pending_handoff`。
- Webhook 反向同步人工接起与关闭，并按 Workspace 策略恢复或保持静默。
- 工作时间/节假日/手动开关判定离线，离线留言进入可认领队列。

**Non-Goals:**

- 客服在线状态/presence 与排班系统；模型自评接管；外部工单集成；接管摘要模型生成；控制台页面。

## Decisions

### 1. 数据模型与迁移

`0025-handoff-schema.sql`：

- `support.conversations` 增加 `handoff_status`（`none`/`pending`/`awaiting`/`human`/`closed`）。
- `support.handoffs`（id, tenant/workspace/conversation, reason, status(`pending`/`synced`/`failed`), summary jsonb, requested_by_type/user_id, attempts, last_error, created_at, synced_at）。
- `support.offline_messages`（id, tenant/workspace/conversation/contact, content, contact_info jsonb, status(`pending`/`claimed`/`closed`), claimed_by, created_at, claimed_at, closed_at, expires_at）。
- `tenant.workspace_handoff_settings`（workspace_id 唯一, tenant_id, timezone, weekly_hours jsonb, holidays jsonb, offline_message, expected_reply, manual_offline boolean, recovery_strategy(`resume_ai`/`stay_silent`), chatwoot_team_id, chatwoot_assignee_id, updated_at）。

`0026-handoff-permissions.sql`：`handoff:read`（tenant_admin、agent）、`handoff:manage`（tenant_admin、agent）。

所有新表启用 RLS（owner：support/tenant schema）。

### 2. 接管请求与状态迁移

`modules/handoff/service.py`：

1. `request_handoff(tenant, workspace, conversation, reason, summary, actor)`：
   - CAS `UPDATE conversations SET ai_status='pending_handoff', handoff_status='pending', state_version=state_version+1 WHERE id=? AND state_version=? AND ai_status NOT IN (human statuses)`。
   - 影响 0 行：若已是 pending/awaiting/human，返回既有 Handoff；否则 409。
   - 写入 Handoff（summary 为确定性模板：原因、最后客户消息摘要、Run 草稿摘要、工具状态、引用数）。
   - 取消未完成 Run：`state IN (queued, running, awaiting_tool, awaiting_confirmation)` → `cancelled`（无 fencing，`0016` 收紧）。
   - 入队 outbox `handoff.sync`。
2. `sync_handoff(handoff_id)`（worker handler）：
   - 加载 Handoff/会话/渠道/映射；调用 `HandoffSync`（channel_mapping）。
   - 成功：CAS `awaiting_human` + handoff `synced`；失败：记录 attempts/error，抛 `ProcessingError` 让 outbox 退避重试；超过上限由 outbox 死信并记录告警日志。
3. 审计：接管触发（allow）、同步结果、人工接起、恢复决策。

### 3. Chatwoot 同步动作

`channel_mapping/handoff_sync.py`：

- `apply(account_id, conversation_id, token, summary, team_id, assignee_id)`：添加 `ai-handoff` 标签 → `toggle_status open` → 写 private note → 可选分配（`POST /assignments`）。
- ChatwootClient 增加 `assign_conversation` 与 `toggle_status`，全部经统一出站 `platform` 档；错误映射沿用 `ChatwootError.kind`。
- token 复用 `ReplySender` 的 account user token 逻辑（抽取 `resolve_account_token` 或共享方法）。

### 4. 反向同步与恢复

`support_adapter` 处理 `conversation_updated`/`conversation_status_changed`（此前只标记 published）：

- 解析 `meta.assignee.type`/`meta.assignee.id` 与 `status`；幂等键为 delivery id。
- assignee `user` 且 `ai_status ∈ {pending_handoff, awaiting_human}` → `human_processing`、`handoff_status='human'`。
- `agent_bot` assignee 忽略。
- status `resolved`/`closed` 且处于人工状态 → `human_closed`，读取 Workspace 策略：
  - `resume_ai` → `ai_status='ai_replied'`（下一条客户消息可创建 Run）。
  - `stay_silent`（默认）→ 保持 `human_closed`。
- 入站消息门禁：`support_adapter` 在创建 Run 前读取会话 `ai_status`；`{pending_handoff, awaiting_human, human_processing, human_closed, resolved, closed}` 下只记录消息并标记 published，不 claim/不入队。
- 发送门禁（`0014`）的阻断集合扩为同一组状态。

### 5. 工作时间与离线

`modules/handoff/hours.py`：

- 配置结构：`weekly_hours={"mon":[["09:00","18:00"]],...}`、`holidays=["2026-01-01",...]`、`timezone="Asia/Shanghai"`、`manual_offline`。
- `is_offline(settings, now)`：无配置 → False；`manual_offline` → True；节假日 → True；当天无时段或不在区间 → True。使用 `zoneinfo`，非法时区回退 UTC 并告警。
- 配置 API `GET/PUT /workspaces/{id}/handoff-settings`（`handoff:manage`），校验时区/时间格式/策略枚举。

### 6. 离线留言

- 离线时接管请求或业务请求失败：`record_offline` 写 `pending` 留言（最后客户消息、联系方式、Run 摘要），返回离线提示文本（`offline_message` + 可选预计回复时间）。
- API：`GET /workspaces/{id}/offline-messages?status=pending`、`POST /offline-messages/{id}/claim`、`POST /offline-messages/{id}/close`；认领 CAS `pending→claimed`。
- 保留：查询过滤 `expires_at > now()`；删除由后续运维任务处理（文档记录 30 天）。

### 7. 运行时规则

`agent_runtime` 在 Run 结束后、草稿前评估：

- `retrieval_meta` 标记无依据 → `no_evidence`。
- 工具摘要中存在 `IDENTITY_INSUFFICIENT` → `identity_insufficient`；`RISK_NOT_ALLOWED` → `high_risk`；连续 ≥2 次 `FAILED` → `tool_failures`。
- 最后客户消息命中关键词（`转人工`/`人工客服`/`找人工`/`投诉`）→ `customer_request`。
- 命中即调用 HandoffService 并跳过草稿；未命中保持 A1/A2。

## Risks / Trade-offs

- **无 fencing 时取消 Run 有竞态** → 0016 用 fencing 收口；本变更测试覆盖重复接管与人工接起后的静默。
- **Outbox 同步失败导致长时间 pending_handoff** → 退避重试 + 死信告警；人工工作台仍可通过标签/平台状态看到。
- **工作时间配置错误把在线误判为离线** → 无配置默认在线；配置校验 + 手动开关；告警非法时区。
- **反向同步字段依赖 Chatwoot payload** → 以真实合约样本测试 assignee/status 解析；未知字段忽略。
- **摘要可能包含敏感内容** → 只存确定性摘要（截断正文、工具状态），不含凭证。
- **离线留言保留** → 查询过滤 + 后续清理任务，文档标注 30 天。

## Migration Plan

1. 应用 `0025`/`0026`；历史会话 `handoff_status='none'`。
2. 部署后仅新接管产生记录；已有 `ai_status` 人工状态会话按反向同步逐步对齐。
3. 回滚：停用 handoff worker 与端点，回滚迁移；已产生的接管/留言保留只读。
