# Design

## Context

`0011` 已把工具校验链的第 4/5 步收敛为 `IdentityCheck` 端口，但默认实现是 `ConservativeIdentityCheck`（声明需要身份即拒绝）。平台目前没有 `support_contacts` 表：`0004` 只保存事件与消息，`NormalizedEvent` 也不携带 `sender_id`；`support.conversations` 没有联系人列。`channel_mapping` 的 provisioning 未保存 inbox 的 Widget HMAC token。ADR-006 已定案：企业 ES256 JWS + 每 Workspace JWKS，Widget HMAC → T1，平台不签发凭证，T3 交 `0014`。

约束：JWKS 拉取属于出站访问，必须经 `0011` 的 `OutboundGateway`；`docs/` 中的事实源已在 ADR-006 决策中更新；不得记录凭证、签名或 HMAC 密钥原文。

## Goals / Non-Goals

**Goals:**

- 联系人、客户身份、绑定、凭证、验证记录以租户/工作空间为边界持久化，可审计、可撤销。
- 企业 JWS 与 Widget HMAC 两条建立路径都能独立验收（含过期、篡改、重放、跨租户）。
- 工具校验链第 4/5 步改为真实判定，且判定结果可由自动化测试构造。
- JWKS 轮换、未知 `kid`、不可达等失败路径 fail-closed。

**Non-Goals:**

- 不实现 T3 二次认证、OTP 发送或审批流（`0014`）。
- 不实现跨渠道联系人合并、身份数据导出/删除。
- 不实现平台签发客户凭证或静态公钥上传（ADR-006 的重新评估条件）。
- 不做控制台页面与 IP 级限流（限流属于 `0021`）。

## Decisions

### 1. 数据模型与迁移

`0019-identity-schema.sql`：

- `support.support_contacts`（id, tenant_id, workspace_id, channel_id, external_contact_id, display_name, identifiers jsonb, created_at, updated_at；`UNIQUE (channel_id, external_contact_id)`；RLS）。
- `support.conversations` 增加 `contact_id uuid`（可空，FK → support_contacts）。
- `identity.customer_identities`（id, tenant_id, workspace_id, customer_id, trust_level, status；`UNIQUE (tenant_id, workspace_id, customer_id)`）。
- `identity.identity_credentials`（jti text PK, tenant_id, workspace_id, customer_id, issuer, audience, scope text, auth_level, resources jsonb, issued_at, expires_at, revoked_at）。
- `identity.contact_identity_links`（id, tenant_id, workspace_id, contact_id, customer_identity_id, source, credential_jti, verified_at, expires_at, status；`UNIQUE (contact_id, customer_identity_id)`）。
- `identity.verifications`（id, tenant_id, workspace_id, kind, nonce, subject, created_at；`UNIQUE (tenant_id, kind, nonce)`，用于 Widget 重放与清理）。
- `identity.trust_configs`（id, tenant_id, workspace_id, issuer, jwks_url, algorithms text[], status；`UNIQUE (workspace_id, issuer)`）。
- `tooling.tool_versions.resource_param text`（可空；不可变触发器覆盖新列无需改动）。

`0020-identity-permissions.sql`：`identity:read`（tenant_admin、agent）、`identity:manage`（tenant_admin）。

替代方案：把 `customer_identities` 放进 `tenant` schema。否决——身份是独立能力域，§3.2 已划出 `identity`。

### 2. 联系人建立与解析

`NormalizedEvent` 增加 `sender_id`（来自投影的 `sender_id`）。消息处理在 `conversations.ensure` 后按 `(channel_id, external_contact_id)` upsert 联系人，并写入 `conversations.contact_id`；`contact.created/updated` 事件同样 upsert。`external_contact_id` 缺失时跳过并保持 T0。

`ContactResolver` 负责：
- `find_by_external(channel_id, external_contact_id)`
- `create_for_channel(...)`
- `find_for_conversation(conversation_id)`（读 `conversations.contact_id`）

Widget/企业验证入口用 `conversation_id` 或 `(channel_id, external_contact_id)` 定位联系人；企业入口也接受平台 `contact_id` 供服务端集成使用。所有入口都校验联系人属于目标 Workspace。

### 3. 企业凭证验证与 JWKS

`identity/jws.py`：

- 只接受 `alg=ES256` 与 `typ=JWT`；拒绝 `none`/`HS*`。
- `verify_credential(workspace_id, token)` 顺序：解析 header → `kid` → JWKS（缓存/刷新）→ 签名 → `iss` 允许列表 → `aud == settings.identity_audience` → `iat/exp`（±60s）→ `jti` 写入（唯一约束冲突即重放）→ `tenant_id/workspace_id` 匹配 → `auth_level` 解析。
- JWKS 客户端 `JwksCache`：按 `(workspace_id, issuer)` 缓存 5 分钟；未知 `kid` 触发一次刷新，30 秒内不重复刷新；请求经 `OutboundGateway.send`，要求 https、≤64KB、5s 超时；解析 `{"keys":[{"kid","kty","crv","x","y","alg"}]}`，用 `jwt.PyJWK` 构造公钥。
- 所有失败统一抛 `IdentityError("IDENTITY_CREDENTIAL_INVALID")`，不区分原因给调用方。

`identity/enterprise.py`：`EnterpriseVerifier.verify(workspace_id, contact, token)` 返回 `VerifiedIdentity(customer_id, level, resources, expires_at, jti)`；成功写 `identity_credentials`（jti 唯一）与链接；链接有效期 `min(exp, now+24h)`。

### 4. Widget HMAC

`identity/widget.py`：签名原文 `f"{identifier}.{timestamp}"`，`HMAC-SHA256`，`compare_digest`；时间窗 ±300 秒；nonce 长度与字符集受限，写入 `identity.verifications`（唯一冲突即重放）。密钥从 `integration.secrets`（scope `widget_hmac`, ref `channel_id`）解密；缺失即失败。

`channel_mapping.provisioning` 在 inbox 创建后尝试读取 Chatwoot inbox 的 `hmac_token` 并加密保存；读取不到时，管理员可通过身份配置接口写入。该 token 不进入任何 API 响应。

### 5. 等级与归属判定

`identity/service.py` 实现 `IdentityCheck` 端口（替换保守实现）：

- `check_identity`：`required = version.identity_level`（None/T0 → 通过）。解析联系人 → 有效链接（`status='active' AND expires_at > now()`）→ 取最高等级。`T3` 一律 `IDENTITY_INSUFFICIENT`；不足同样返回该码。
- `check_ownership`：未要求归属 → 通过；要求时取 `version.resource_param` 对应的参数值作为资源标识，查找该联系人当前有效 enterprise 链接所引用凭证的 `resources` claim；不包含即 `RESOURCE_NOT_OWNED`。
- 判定前先在同一事务读取，避免缓存；任何凭证异常视为无绑定（降级）。
- 端口上下文扩展 `conversation_id` 与 `resource_ref`；`tooling/chain.py` 从 `version.resource_param` 取 `resource_ref`，`tooling/executor.py` 传入 `conversation_id`。

`ToolVersion` 创建校验：`ownership_required` 为真时 `resource_param` 必填，且必须是 `request_schema.properties` 的键；否则 `PARAM_INVALID`。

### 6. 接口面

公开（签名即认证）：

- `POST /identity/widget/verify`：`{workspace_id, channel_id, external_contact_id, identifier, timestamp, signature, nonce}`。
- `POST /identity/enterprise/verify`：`{workspace_id, credential, conversation_id | contact_id | (channel_id + external_contact_id)}`。
- `POST /identity/enterprise/revoke`：`{workspace_id, credential}`，要求 `event=revoke`，按 `sub` 失效该客户在该 Workspace 的全部链接。

管理（`identity:manage` / `identity:read`）：

- `GET/PUT /workspaces/{id}/identity-config`：issuer/JWKS 配置与 Widget 密钥录入（只写不回显）。
- `GET /workspaces/{id}/identity-links`、`DELETE /workspaces/{id}/identity-links/{link_id}`：查看与吊销。

内部契约 `POST /internal/v1/identity/resolve` 按 ADR-005 保持进程内实现，不新增 HTTP 端点。

替代方案：把验证放进 Chatwoot webhook。否决——联系人事件不带 Widget hash，企业 SSO 也不经过 Chatwoot。

### 7. 撤销与生命周期

- 管理员吊销：链接置 `expired`，写审计。
- 企业撤销：验证撤销 JWT（同 issuer/aud/时间窗，`event=revoke`），把该客户在该 Workspace 的全部链接置 `expired`，并把其凭证行 `revoked_at` 置为 now。
- 过期由查询条件承担，不依赖后台任务；`verifications`/`identity_credentials` 的清理留给后续运维变更。

### 8. 审计与信息保护

验证成功写 `audit_logs`（`action=identity.verify`，`decision=allow`），失败/撤销写 `deny`；`details` 只含 issuer、来源、等级、jti 摘要（不写凭证或签名）。日志与错误响应不区分"配置缺失"和"凭证无效"。

## Risks / Trade-offs

- **Widget HMAC 密钥同步依赖 Chatwoot 字段可用性** → 读取失败时管理员可手工录入，端点对缺失密钥 fail-closed；后续若 Chatwoot 不返回 token，评估改用平台自有密钥并在 widget 集成侧替换。
- **JWKS 不可达导致全部企业验证失败** → 缓存期内可继续验证；未知 `kid` 刷新失败即拒绝。监控刷新失败率，必要时增加静态公钥兜底（ADR-006 重新评估条件）。
- **`resources` claim 依赖企业正确签发** → 平台只做包含判定，不推断；缺失即拒绝，避免默认放行。
- **企业撤销后旧凭证仍可在有效期内重新绑定** → 通过 15 分钟上限与撤销事件窗口限制；如需强一致撤销需企业同步缩短有效期（已记录在规格中）。
- **T3 全部拒绝可能影响少部分工具** → 明确由 `0014` 放开，避免在 0012 内引入未定义的二次认证。
- **公开验证端点可被滥用** → 当前只做签名/时间窗/nonce 校验，IP 限流与配额在 `0021` 补齐。

## Migration Plan

1. 应用 `0019`/`0020`；回滚按 down migration 删除 identity schema、联系人列、`resource_param` 与权限点。
2. 联系人表上线后，历史会话没有 `contact_id`；首次新消息或身份验证时补写，不回填历史（无身份链接可依赖）。
3. `tool_versions.resource_param` 为空的历史版本保持原行为（要求归属但无参数时按 `RESOURCE_NOT_OWNED` 拒绝）。
4. 回滚顺序：先停用身份端点与工具归属校验，再回滚迁移。
