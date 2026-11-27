# Proposal

## Why

`0004` 归档后，所有真实投递都停在 `pending_mapping`：`chatwoot_mappings` / `channels` 两张表不存在，`MappingResolver` 恒返回 `Unresolved`，事件无法归属租户，`0007` 因此没有任何可消费的输入。M1 退出标准「Workspace ↔ Chatwoot Account / Inbox 映射与生命周期同步可用」也仍然空白。

同时有两处已明确移交的前提：`0003` 的 proposal 把 ADR-012 的 Account 开通编排划给本变更；`0004` 的 design D8 把 per-account webhook secret 的加密存储留给本变更。

## What Changes

- 建立映射数据模型：`support.chatwoot_mappings`（workspace 唯一 ↔ account）、`support.channels`（`(workspace_id, inbox_id)` 唯一，`default_agent_id` 预留）、`integration.secrets`（信封加密的密钥存储）。
- 实现 Chatwoot 客户端：Platform API（Account / User / AccountUser / token）与 Account API（Inbox / Webhook），只允许访问运营配置的 base URL。
- 实现 ADR-012 的开通编排：创建映射行 `provisioning` → Account → User → AccountUser → Inbox → Webhook → `active`；每步可重入，失败置 `sync_failed` 并保留补偿信息。
- 提供手工登记已有 Account 的路径（ADR-012 方案 C 的兜底分支）。
- 实现渠道 API：`GET/POST /workspaces/{id}/channels`、`PATCH /channels/{id}`，权限点 `channel:read` / `channel:manage`。
- 实现 `MappingResolver`：按 inbox 精确解析 workspace/channel；解不出时保持 `pending_mapping`，不回退到"猜租户"。
- 映射建立后回填：以 outbox 事件驱动，把该 account/inbox 的 `pending_mapping` 事件重新入队消费。
- per-account webhook secret 写入 `integration.secrets`，验签按 `account_id` 取密钥，进程级 `CHATWOOT_WEBHOOK_SECRETS` 仅作兜底。

## Capabilities

### New Capabilities

- `channel-mapping`：Workspace 与 Chatwoot Account / Inbox 的映射、账号开通编排、映射解析与待映射事件回填、渠道密钥存储。

### Modified Capabilities

- 无。`support-adapter` 的行为契约不变——`0004` 已写明"无法解析时 `pending_mapping`"，本变更只是让解析从恒失败变为可成功。

## Impact

- **代码**：`apps/saas-api` 新增 `modules/channel_mapping/`（编排、CRUD、解析实现）；`support_adapter` 增加回填处理；Ingress 验签改为按 account 取密钥。
- **接口**：新增渠道管理端点并扩展 `packages/api-contracts/openapi.yaml`；不新增公开端点。
- **数据**：新增 3 张表与 2 个权限点；不触碰 Chatwoot 数据库。
- **配置**：新增 `CHATWOOT_BASE_URL`、`CHATWOOT_PLATFORM_TOKEN`、`SECRET_ENCRYPTION_KEY`。
- **部署**：`saas-worker` 增加映射回填与 `sync_failed` 重试处理；无新增进程。
- **文档**：更新事实源 §19 M1 与附录 B、§20.9；ADR-012 的密码策略分支回写。
- **前置依赖**：`0003`（租户/workspace/RBAC）、`0004`（`MappingResolver` 端口、outbox worker、`support_events`）、ADR-012（已定）。
- **后续依赖**：`0006` 给 `channels.default_agent_id` 加绑定；`0007` 消费回填后的标准事件。

## Out of Scope

- **不做控制台页面**：延续 `0003`/`0004` 的做法，`channels` 模块保持占位，本变更只交付 API 与测试。
- **不做 `chatwoot_user_mappings`（§6.6 人工客服成员同步）**：成员加入/移除 Inbox 的同步属于人工协作范围，与渠道映射分属不同能力。
- **不做 `default_agent_id` 绑定**：列先留空，`0006-agent-config-and-versioning` 建立 Agent 后再加外键与接口。
- **不做 Outbound Security 包裹**：`0013` 尚未实现；本变更的出站只允许运营配置的 Chatwoot base URL，不接受任何租户提供的 URL，并在 design 中记录 `0013` 的接入点。
- **不做会话状态反向同步（§10.2）**：属 `0007`/`0015`。
- **不做 SMTP / Chatwoot 管理员登录邀请**：开通只保证 AI 所需的 Account/User/AccountUser/Inbox/Webhook；人工登录策略见 design 的开放问题。
- **不引入 Redis 或外部调度器**：`sync_failed` 重试由现有 Worker 扫表实现。
