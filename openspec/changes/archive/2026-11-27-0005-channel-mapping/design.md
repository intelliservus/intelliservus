# Design

## Context

见 `proposal.md`。影响实现的现状：

- `0004` 已交付 `MappingResolver` 端口（返回 `ChannelMapping` 或 `Unresolved`）、`support_events`（`tenant_id` 可空）、outbox Worker 与 `saas_ingress` 角色（只有 INSERT，没有 SELECT）。
- `0003` 的租户模型、`tenant_context` 与 RLS 已就位；权限点由 `iam.permissions` 与角色绑定决定，现有租户的 `role_permissions` 需要迁移回填。
- ADR-012 已实测 CE `v4.20.1` 的 Platform API（Account → User → AccountUser，以及 `users/{id}/token`）。
- Outbound Security（`0013`）尚未实现，本变更的出站只能是运营配置的固定目标。

## Goals / Non-Goals

**Goals:**

- 事件从 `pending_mapping` 迁出：映射建立即可解析，历史事件可回填。
- 开通失败可重入、可观察、可人工兜底，不产生重复 Account。
- 渠道密钥只以密文落库，且不要求给 Ingress 角色开放任何 SELECT。
- `0006` / `0007` 接入时不需要改本变更的表结构。

**Non-Goals:**

- 不做控制台页面与前端契约（`channels` 模块保持占位）。
- 不做人工客服成员同步（`chatwoot_user_mappings`）。
- 不做 Agent 绑定、会话状态同步、Outbound Security 包裹。
- 不做自动删除失败开通产生的上游 Account（破坏性动作留给运维）。

## Decisions

### D1. 数据模型

| 表 | 关键字段与约束 |
|---|---|
| `support.chatwoot_mappings` | `workspace_id UNIQUE`、`account_id UNIQUE NULLS DISTINCT`、`status`（`provisioning`/`active`/`sync_failed`/`unavailable`/`disabled`）、`provisioning_step`、`last_error`、`next_retry_at` |
| `support.channels` | `id`、`tenant_id`、`workspace_id`、`inbox_id`、`display_name`、`status`、`default_agent_id`（可空，`0006` 加外键）、`UNIQUE (workspace_id, inbox_id)` |
| `integration.secrets` | `scope`、`ref_key`、`ciphertext`、`previous_ciphertext`、`key_version`、`rotated_at`、`UNIQUE (scope, ref_key)`；不设 `tenant_id`——Webhook 到达时尚未解析租户 |

`chatwoot_mappings` 在调用上游之前先插入，`account_id` 与 `provisioning_step` 随步骤推进更新；这是可重入的基础。两张 `support` 表启用 RLS（与 `0004` 相同的 `tenant_isolation` 策略），`integration.secrets` 不开 RLS、只能经服务层访问。

### D2. 解析语义

`MappingResolver` 的实现直接在 Worker 的平台作用域事务内查询：

- 事件带 inbox → `channels JOIN chatwoot_mappings` 精确匹配，命中返回 `ChannelMapping`，否则 `Unresolved("inbox_not_mapped")`。
- 事件不带 inbox（联系人/账户级元数据）→ 命中映射即返回 `tenant/workspace`、`channel_id = None`，否则 `Unresolved("account_not_mapped")`。
- 任何情况下都不读 payload 里的租户字段，也不允许"仅按 account 归属消息"。

### D3. 开通编排与幂等

步骤固定为 `account → user → account_user → inbox → webhook`，每步在同一映射行上推进：

1. 事务内插入 `provisioning` 行（`workspace_id` 唯一键挡住并发重复开通），提交。
2. 读取当前 `provisioning_step` 与已写入的外部 ID，跳过已完成步骤。
3. 调用上游（不持数据库事务），随后事务内更新该行；成功写入 `account_id` 等外部 ID 并推进步骤。

崩溃窗口的兜底：Account 名称追加不可变标记 `[ws:<workspace_uuid>]`；重入时先按标记搜索 Platform 账号，命中则复用。这是唯一需要扫描上游的步骤，其余步骤都用已持久化的 ID。

开通创建的是**服务用户**（`ws-<workspace_id>@<service_domain>`），随机密码且不落库；账户级 Inbox/Webhook 调用使用 `users/{id}/token` 的临时 token，配置完成即丢弃。分步状态（user/inbox/webhook 的外部 ID）存在 `provisioning_state`。

### D4. 重试由 outbox 驱动，不新增调度器

失败时把映射置 `sync_failed`，并投递 `mapping.provision` 类型的 outbox 事件，`available_at = next_retry_at`。Worker 复用 `0004` 的领取、退避与死信机制：

- 瞬时错误（5xx / 429 / 超时）：1m → 5m → 15m → 1h → 24h，之后保持 24h。
- 永久错误（4xx，除 429）：同样投递重试事件但间隔 24h，便于上游修复后自愈。
- Platform API 404/403：置 `unavailable`，不自动重试，API 响应提示改用手工登记。

不开新表、不开新进程，也不复用 `outbox_events.attempt` 作为业务重试计数（每次失败是新事件，携带 `retry_of`）。

### D5. 回填的幂等

映射变为 `active` 时投递 `mapping.backfill` 事件，payload 含 `account_id`。处理逻辑：

```sql
INSERT INTO integration.outbox_events (...)
SELECT ...
  FROM support.support_events s
 WHERE s.status = 'pending_mapping'
   AND s.payload->>'account_id' = $1
   AND NOT EXISTS (
     SELECT 1 FROM integration.outbox_events o
      WHERE o.payload->>'support_event_id' = s.id::text
   )
```

`NOT EXISTS` 让重复触发回填不产生重复处理；已发布的事件不再是 `pending_mapping`，自然被排除。

### D6. Chatwoot 客户端与出站边界

单一 `ChatwootClient`（httpx.AsyncClient）：

- `base_url` 只来自 `CHATWOOT_BASE_URL`，不接受任何租户提供的 URL；关闭自动重定向。
- 超时 10s；只在编排层重试，客户端本身不对 POST 自动重试。
- 错误归类为 `not_found` / `unauthorized` / `invalid` / `transient`，直接映射到 `sync_failed` 的重试策略。
- `0013` 落地前的过渡约束写入代码注释：所有出站经由该客户端，便于后续统一包裹；不引入第二条出站路径。

### D7. 密钥存储与验签集成

- AES-GCM（`cryptography`），密钥来自 `SECRET_ENCRYPTION_KEY`（base64 32 字节），AAD 为 `"{scope}:{ref_key}"`，启动时校验长度。
- 开通 Webhook 后把 secret 写入 `integration.secrets(scope='chatwoot_webhook', ref_key=account_id)`。
- 验签顺序调整：先以应用角色（`tenant_context(pool, None)`）读取该 account 的 secret，再进入 `ingress_context` 写事务。这样 **不需要** 给 `saas_ingress` 增加 SELECT 权限；查不到记录时回退到 `CHATWOOT_WEBHOOK_SECRETS`。
- 轮换：写入 `previous_ciphertext`，验签依次尝试新、旧；窗口结束后由运维清空。

### D8. 权限与 API 形状

- 权限点：`channel:read`（`GET`）与 `channel:manage`（`POST`/`PATCH`）。
- 角色：`tenant_admin` 两者都有；`agent` 只有 `channel:read`；`PLATFORM_PERMISSIONS` 两者都有。
- 迁移需回填**已有租户**的 `role_permissions`（按角色名匹配），否则线上存量租户会立刻 403。
- 端点沿用 `§12.3`：`GET/POST /workspaces/{id}/channels`、`PATCH /channels/{id}`；开通与手工登记挂在 `POST /workspaces/{id}/channels` 的请求体分支上（`mode = "provision" | "register"`），避免新增未在事实源列出的端点。
- 错误码全部复用现有目录：`PARAM_INVALID`、`RESOURCE_CONFLICT`、`AUTH_FORBIDDEN`、`SYS_DEPENDENCY_UNAVAILABLE`。

### D9. 手工登记（方案 C）

`mode = "register"` 时：

1. 用 Account API 读取 account 与 inbox 列表，确认存在。
2. 校验 `account_id` 未被占用。
3. 写 `chatwoot_mappings`（`active`）与所选 inbox 的 `channels`。
4. 不创建 Webhook；响应提示需要在 Chatwoot 侧手工配置并登记 secret，secret 通过同一 `integration.secrets` 写入。

## Risks / Trade-offs

- [崩溃后产生重复 Account] → 名称标记 + 重入时按标记搜索；仍无法完全消除（上游无幂等键），文档记录清理步骤。
- [CE 收紧 Platform API] → `unavailable` 状态 + 手工登记分支，保证产品可用。
- [出站未经 Outbound Security] → 目标是运营配置的固定域名、无租户可控 URL、无重定向；`0013` 落地时把客户端替换为受控连接器。
- [回填造成瞬时负载] → 单次回填按 account 分批（每批 200 条），并复用 outbox 的重试与死信。
- [RLS 与平台作用域] → 解析与回填走平台作用域读取映射；写入渠道仍由租户作用域完成，跨租户负向测试覆盖。
- [密钥轮换窗口内旧密钥仍有效] → `previous_ciphertext` 双验证，窗口长度由运维控制。

## Migration Plan

1. `0006-channel-mapping-schema.sql`：建三张表、RLS、授权，`default_agent_id` 预留。
2. `0007-channel-permissions.sql`：插入 `channel:read` / `channel:manage`，并回填存量 `tenant_admin` / `agent` 角色。
3. 部署顺序：迁移 → `saas-api`（渠道 API 与验签读取）→ `saas-worker`（回填与重试）。Worker 未就绪时事件继续停在 `pending_mapping`，不丢数据。
4. 配置：`CHATWOOT_BASE_URL`、`CHATWOOT_PLATFORM_TOKEN`（可用 `integration.secrets` 覆盖）、`SECRET_ENCRYPTION_KEY`。
5. 回滚：先停 Worker，再回滚 API，最后按 down migration 删表；已写入上游的 Account 由运维手工清理。

## Open Questions

- Chatwoot 管理员密码策略：本变更创建 User 时使用随机密码且不落库，人工登录改由 `users/{id}/token` 或 SMTP 重置；SMTP 可用性确认后再决定是否自动发邀请。
- 失败开通遗留的上游 Account 是否需要自动补偿删除：当前定为手工清理，等真实失败率数据后再评估。
