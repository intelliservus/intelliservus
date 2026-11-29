# Design

## Context

`0007` 的 A0 Run 只写 `agent_runs.output_draft`，没有会话状态列；`support.conversations` 目前只有外部标识与渠道，缺少 `ai_status`/`state_version`；`agent_runs` 没有 fencing/租约（ADR-011 未定，属于 `0016`）。`0011` 的 A1 R2/R3 直接返回 `CONFIRMATION_REQUIRED` 并置 `DENIED`；`0012` 的 T3 一律 `IDENTITY_INSUFFICIENT`。`0005` 的开通编排签发过 account user token 但未持久化，无法用于发送。ADR-015 决定使用平台服务用户身份发送。

## Goals / Non-Goals

**Goals:**

- A1 草稿可生成、同步到 Chatwoot、人工确认/修改/拒绝、超时与采纳识别。
- A2 授权内自动发送，与 A1 共用发送门禁；并发下至多一次公开回复（最小 CAS）。
- 工具在 A1 下等待人工审批并可在同一幂等键上恢复。
- T3 通过 OTP 挑战 + 授权窗口放行。

**Non-Goals:**

- fencing token、租约续期与 INV-01~05（`0016`）；handoff 状态迁移（`0015`）。
- 真实短信/邮件 OTP 供应商；控制台页面；评测门禁。

## Decisions

### 1. 数据模型与迁移

`0022-autonomy-schema.sql`：

- `support.conversations` 增加 `ai_status`（§4.1 十态，默认 `ai_replied`）、`state_version bigint NOT NULL DEFAULT 0`、`ai_draft_state`（`none`/`pending`）。
- `support.messages` 增加 `sender_type text`、`is_ai boolean NOT NULL DEFAULT false`。
- `agent.reply_drafts`：id, tenant/workspace/conversation/agent_run_id（唯一）, content, confirmed_content, state（`pending`/`sending`/`sent`/`rejected`/`expired`/`adopted_manually`/`failed`）, source_autonomy（`A1`/`A2`）, note_external_id, decided_by, decided_at, reason, created_at, expires_at, sent_at。
- `tooling.tool_approvals`：id, execution_id（唯一）, tenant/workspace, risk_level, state（`pending`/`approved`/`rejected`/`expired`）, requested_at, expires_at, decided_by, decided_at, note。
- `identity.t3_challenges`：id, tenant/workspace/conversation/contact/customer_identity, code_hash, salt, attempts, max_attempts, expires_at, consumed_at。
- `identity.t3_grants`：id, tenant/workspace/contact/customer_identity, expires_at；按 contact 查询有效授权。

`0023-autonomy-permissions.sql`：`run:confirm`（tenant_admin、agent）、`tool:approve`（tenant_admin）。

### 2. 草稿生命周期

`agent_runtime/drafts.py` + `repositories`：

- Run 成功后：A1 创建 `pending` 草稿（`expires_at=now+30min`），会话 `ai_draft_state=pending`；A2 创建草稿并立即进入发送流程（`source_autonomy=A2`）。
- 确认：CAS `pending→sending`（条件 `expires_at > now()`），调用发送门禁与发送器；成功 `sent`、失败按错误分类回 `pending`（可重试）或 `failed`（永久）。
- 修改：确认请求可携带新文本，保存 `confirmed_content` 并写审计 diff。
- 拒绝：`pending→rejected` 记录原因；可选触发转人工（`0015` 前只记录标记）。
- 超时：查询时按 `expires_at` 视为 `expired`；后台清理不阻塞请求。删除 `ai-draft` 标签在终态执行。
- 查询/确认接口挂 `run:read` / `run:confirm`；内部 `POST /internal/v1/drafts/{runId}/confirm` 按 ADR-005 保持进程内契约。

### 3. 发送门禁与 CAS

`agent_runtime/delivery.py`：

1. 读取 Run：必须 `succeeded` 且 `output_draft`/草稿非空。
2. 读取会话：`ai_status` 不在 `{pending_handoff, awaiting_human, human_processing, closed}`；`ai_draft_state=pending` 或 A2。
3. 连续回复：统计近 5 分钟 `support.messages` 中 `direction=outbound AND is_ai=true`，达到 3 条即拒绝。
4. 占用发送权：`UPDATE conversations SET ai_status='ai_replied', state_version=state_version+1, ai_draft_state='none' WHERE id=%s AND state_version=%s AND ai_status NOT IN (...)`；影响 0 行即并发冲突。
5. 调 `ReplySender.send`；成功写消息、审计、草稿 `sent`。
6. 发送失败：可重试错误把会话置 `error`、草稿回 `pending`（人工可重试）；永久错误草稿 `failed`。均记录 trace 与原因。
7. 发送前再次读取草稿状态与 `state_version`，防止确认与采纳竞态。

限制：本变更没有 fencing token；`0014` 用 `state_version` CAS 保证同一草稿至多一次公开回复，租约与过期 Worker 由 `0016` 补。

### 4. Chatwoot 发送与草稿同步

`channel_mapping/reply.py` 的 `ReplySender`：

- 依赖 `ChatwootClient` 新增方法：`send_message(account_id, conversation_id, content)`、`create_private_note(...)`、`add_labels`/`remove_labels`。
- 发送身份：account user token。`0005` 的开通流程把 `issue_user_token` 的结果以信封加密存 `integration.secrets`（scope `chatwoot_account_user`，ref account_id）；未存储时回退为每次调用 `issue_user_token`（使用 provisioning_state 的 user_id）。
- private note 内容为草稿全文 + Run 摘要；标签 `ai-draft` 在创建时添加、终态移除。同步失败只告警。
- 发送请求经统一出站 `platform` 档。

### 5. A2 自动发送

Run 成功且快照 `autonomy == "A2"` 时，`AgentRunService` 创建草稿后调用同一 `confirm` 路径，`decided_by=None`、`actor=system`。A2 仍受发送门禁、风险矩阵与 T0–T3 约束；工具调用在 A2 下按 `0011` 矩阵执行。

### 6. 工具审批

- 执行器在链失败码为 `CONFIRMATION_REQUIRED` 时不再直接 `DENIED`：创建/复用执行记录为 `NEEDS_CONFIRMATION`，写 `tool_approvals(pending, expires_at=now+30min)`，返回 409 + executionId。
- `POST /tools/executions/{id}/approve`（`tool:approve`）：CAS 审批 `pending→approved`，再 CAS 执行 `NEEDS_CONFIRMATION→AUTHORIZED`，然后调用 `ToolExecutor.resume(execution_id)`。
- `resume` 复用原执行记录与幂等键：重新解析参数/出站检查，跳过第 7 步（已完成审批），`approved=True` 传入链；第 10 步允许 `NEEDS_CONFIRMATION` 作为可恢复状态。执行成功后写终态；拒绝置 `DENIED`；过期把审批与执行都标记为不可恢复。
- 审批与恢复都写审计（操作者、执行、决定）。

### 7. T3 OTP

`identity/t3.py`：

- `create_challenge(workspace, conversation)`：要求当前联系人存在有效 T2 链接；生成 6 位数字，`salt + sha256(code+salt)` 存储，`max_attempts=3`、`expires_at=now+5min`；通过 `T3Notifier` 发送（默认 `LoggingNotifier` 只记录 challenge id，不记录验证码）。
- `verify(workspace, conversation, code)`：检查过期/尝试次数；成功后写 `t3_grants(expires_at=now+5min)` 并把挑战置 consumed。
- `IdentityService.check_identity` 在 required=T3 时：先按 T2 逻辑取有效链接，再查该联系人未过期 grant；两者都满足才放行。
- 链接撤销/过期时 grant 自然因链接检查失败而失效。
- 端点：`POST /identity/t3/challenge`、`POST /identity/t3/verify`（workspace + conversation 作为能力标识，挑战限制尝试次数；管理端可在后续收敛）。

### 8. 人工出站与采纳

`support_adapter` 过滤链调整：`message_type=outgoing` 且 `sender_type ∈ {user, agent}` 不作为 Run 输入，但持久化消息（`is_ai=false`、`sender_type`），并调用 `agent_runtime.drafts.mark_adopted(conversation_id)`；`agent_bot`/`bot`/`system` 只持久化。重复投递由 `(conversation_id, external_id)` 唯一约束吸收。

## Risks / Trade-offs

- **无 fencing 的最小 CAS** → 确认/发送与人工接管仍可能出现极小窗口内的竞态；`0016` 用 fencing/租约收口，本变更测试覆盖状态版本冲突与重复确认。
- **发送失败后的状态补偿** → 会话可能短暂 `error`；草稿保留可人工重试，避免重复公开消息。
- **用户 token 存储** → 新增长期凭证；信封加密、按 account 引用、可轮换；读取失败回退现场签发。
- **OTP 无真实投递** → 通知器默认只记录 challenge id，需集成短信/邮件后才能生产使用；端点尝试次数与窗口限制降低滥用风险。
- **A2 自动发送风险** → 仅授权范围内，发送前完整门禁；R3 工具仍默认禁止。
- **超时清理** → 采用读时判定，避免后台任务；长期数据由后续运维清理。

## Migration Plan

1. 应用 `0022`/`0023`；会话状态默认 `ai_replied`、`state_version=0`，历史 Run 不受影响。
2. 部署后新 Run 才创建草稿；历史 `output_draft` 不自动生成草稿。
3. 工具审批上线后，A1 的 R2/R3 执行从 `DENIED` 变为 `NEEDS_CONFIRMATION`；旧执行记录保持原状。
4. 回滚：停用确认/审批/T3 端点，回滚迁移；已发送消息与草稿数据保留只读。
