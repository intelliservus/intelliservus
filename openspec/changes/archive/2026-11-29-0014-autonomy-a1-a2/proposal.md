# Proposal

## Why

平台目前只有 A0 影子模式：Run 产出建议但不发送，工具在 A1 下直接返回 `CONFIRMATION_REQUIRED`，T3 一律不足。M4 要求 A1 草稿经人工确认后发送、A2 授权内自动回复并在发送前二次校验；同时 `0011`/`0012` 把工具确认与 T3 二次认证明确留给本变更。ADR-015 已定发送身份为平台服务用户。

## What Changes

- 会话状态：新增 `ai_status`、`state_version` 与会话级 `ai_draft_state`，发送走 CAS；补齐 §4.1 中与发送相关的状态迁移。
- A1 草稿：Run 成功后写入 `reply_drafts`（pending）、在 Chatwoot 写 private note 并打 `ai-draft` 标签；控制台通过 API 确认/修改/拒绝；确认后经发送门禁发送，拒绝记录原因，超时 30 分钟标记过期并可通知。
- A2 自动回复：Run 成功后按授权范围自动进入发送门禁；发送前重新校验 Run 状态、会话 `ai_status`/`state_version`、接管标记与 5 分钟 3 条上限。
- 发送：新增 Chatwoot 消息发送与标签同步（平台用户 token），发送结果写消息记录、审计与会话状态。
- 采纳识别：人工直接在 Chatwoot 回复时，出站 Webhook 把待处理草稿标记 `adopted_manually`，不再发送。
- 工具确认：A1 下 R2/R3 工具从 `CONFIRMATION_REQUIRED` 改为 `NEEDS_CONFIRMATION` 并创建审批请求；人工批准后以同一幂等键恢复执行，拒绝/过期则终止。
- T3 二次认证：新增 OTP 挑战与校验（哈希存储、次数/时间窗、可插拔通知器），T3 工具在有效授权窗口内放行。
- API：草稿列表/确认/拒绝、工具审批、T3 挑战/校验；内部 `drafts/{runId}/confirm` 按 ADR-005 保持进程内实现。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `agent-runtime`：A1 草稿生命周期、A2 自动发送、发送前门禁、采纳与超时处理。
- `channel-mapping`：AI 回复发送、private note 与 `ai-draft` 标签同步。
- `tool-execution`：`NEEDS_CONFIRMATION` 状态与工具审批恢复执行。
- `customer-identity`：T3 OTP 挑战、校验与授权窗口。
- `support-adapter`：人工出站消息用于草稿采纳识别，不触发新 Run。

## Impact

- **代码**：`agent_runtime` 新增 draft/send 服务与路由；`channel_mapping` 新增回复发送器；`tooling` 增加审批表与恢复路径；`identity` 增加 T3 挑战；`support_adapter` 出站消息触发采纳标记。
- **数据**：`conversations` 状态列；`agent.reply_drafts`；`tooling.tool_approvals`；`identity.t3_challenges`、`identity.t3_grants`；`support.messages` 增加 `sender_type` 与 `is_ai` 标记（用于连续回复上限与采纳识别）。
- **配置**：草稿/审批超时、连续回复上限、OTP 有效期/尝试次数、通知器。
- **接口**：草稿确认/拒绝、工具审批、T3 挑战/校验；OpenAPI 与错误码同步。
- **文档**：事实源 §4.1/§4.2、§5.1、§6.5、§7.4/§7.5、§9.2/§9.3、§12.3/§12.4、§18 ADR-015、§19 M4、§20.9。
- **前置依赖**：`0007`（Run）、`0011`（工具确认状态）、`0012`（T3）、ADR-015（已定）。
- **后续依赖**：`0015`（接管与离线）补 handoff 状态迁移；`0016` 补 fencing/租约与 INV-01~05。

## Out of Scope

- **不做 Agent Bot**：ADR-015 选择平台用户身份。
- **不做接管与离线留言**：`0015`。
- **不做 fencing token/租约与 INV 并发用例**：`0016`；本变更只做最小 CAS 门禁。
- **不接真实短信/邮件 OTP 供应商**：通知器为可插拔接口，测试注入。
- **不做控制台页面**：延续 API-only 节奏。
- **不做评测门禁**：`0017`。
