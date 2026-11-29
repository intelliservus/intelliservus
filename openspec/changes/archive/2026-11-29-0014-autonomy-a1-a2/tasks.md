# Tasks

## 1. 数据与权限

- [x] 1.1 编写 `0022-autonomy-schema.sql`：会话 `ai_status`/`state_version`/`ai_draft_state`、消息 `sender_type`/`is_ai`、`agent.reply_drafts`、`tooling.tool_approvals`、`identity.t3_challenges`/`t3_grants`，含 RLS 与唯一约束。验证：迁移应用/回滚，仓储测试断言唯一与默认值。
- [x] 1.2 编写 `0023-autonomy-permissions.sql`：`run:confirm`（tenant_admin、agent）与 `tool:approve`（tenant_admin），同步 `iam/permissions.py`。验证：权限测试断言角色映射。

## 2. 草稿、门禁与发送

- [x] 2.1 新增 `agent_runtime/drafts.py` 与仓储：创建/查询/确认/拒绝/超时状态、`pending→sending` CAS、审计 diff。验证：并发确认只成功一次，过期草稿不可确认。
- [x] 2.2 Run 成功后创建 A1 草稿并同步 Chatwoot private note 与 `ai-draft` 标签；终态移除标签。验证：A1 Run 产生 `pending` 草稿且无公开消息，同步失败只告警。
- [x] 2.3 实现发送门禁与 CAS：Run 状态、`ai_status`、`state_version`、接管标记、5 分钟 3 条上限；成功后写消息、`ai_replied` 与审计。验证：状态冲突、接管状态、超限与并发确认均不发送。
- [x] 2.4 A2 自动发送：Run 成功后自动走同一门禁与发送器。验证：A2 授权内自动发送一次；门禁失败不发送并保留可处理状态。
- [x] 2.5 采纳与超时：人工出站消息标记 `adopted_manually`；30 分钟未处理标记 `expired`。验证：人工回复后确认返回冲突；超时不可发送。
- [x] 2.6 新增草稿查询与确认/拒绝 API（`run:read` / `run:confirm`），跨租户拒绝。验证：接口测试覆盖权限、跨租户与重复确认。

## 3. Chatwoot 发送

- [x] 3.1 扩展 `ChatwootClient`：发送消息、private note、标签增删；开通时把 account user token 信封加密保存（缺失时现场签发）。验证：客户端测试覆盖成功/401/429/5xx 映射与出站档位。
- [x] 3.2 新增 `ReplySender` 并接入发送门禁。验证：发送写入出站消息记录；标签同步失败不影响发送结果。

## 4. 工具审批

- [x] 4.1 执行器在 `CONFIRMATION_REQUIRED` 时创建 `NEEDS_CONFIRMATION` 执行与审批请求，返回执行标识。验证：A1 R2/R3 不再直接 `DENIED`，不发起网络请求。
- [x] 4.2 新增审批/拒绝 API（`tool:approve`）与 `ToolExecutor.resume`：同一幂等键恢复、重新执行出站与参数校验、只产生一次副作用。验证：批准后执行一次；拒绝/过期不执行；重复批准冲突。

## 5. T3 二次认证

- [x] 5.1 新增 `identity/t3.py`：挑战创建（哈希+盐、5 分钟、3 次尝试、可插拔通知器）、校验与授权窗口。验证：无 T2 拒绝创建；错误码计数与失效；日志无验证码。
- [x] 5.2 `IdentityService.check_identity` 在 T3 时要求有效授权窗口；链接撤销/过期时授权失效。验证：T2+T3 通过、无窗口拒绝、窗口过期拒绝。
- [x] 5.3 新增 `/identity/t3/challenge` 与 `/identity/t3/verify` 端点。验证：接口测试覆盖挑战、校验、尝试上限与跨租户。

## 6. 契约、文档与回归

- [x] 6.1 更新 `packages/api-contracts/openapi.yaml` 并重新生成 `schema.d.ts`；同步事实源 §4.1/§4.2、§6.5、§7.4/§7.5、§9.3、§12.3/§12.4、§18/§19 M4、§20.9。验证：生成 diff 仅预期改动，`pnpm typecheck` 通过。
- [x] 6.2 全量回归与端到端：A1 生成 → 确认 → Chatwoot 发送（假上游）；A2 自动发送；工具审批恢复；T3 挑战→校验→工具执行。验证：`ruff`、`mypy`、`pytest`、`pnpm lint/typecheck/test` 全部通过。

## Workflow follow-up

- 审阅完成后运行 `openspec-archive-change 0014-autonomy-a1-a2` 并同步主 specs。
- 归档后按用户指示提交；未明确要求时不要执行 git 写操作。
