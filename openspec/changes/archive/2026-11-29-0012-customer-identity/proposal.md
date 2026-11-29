# Proposal

## Why

`0011` 的工具校验链第 4/5 步仍由保守端口拒绝，平台没有客户身份、联系人绑定或 T0–T3 等级；M3 的 AC-ID-01/02 无法验收，工具二次授权也无法闭合。ADR-006 已定案（ES256 + JWKS，Widget HMAC → T1，企业 JWS → T2），现在可以落地真实身份能力。

## What Changes

- 新增 `modules/identity/` 与 `identity` schema：`customer_identities`、`support_contacts`（联系人落到 support schema）、`contact_identity_links`、`identity_credentials`、`verifications`、`identity_trust_configs`。
- 联系人建立：入站消息与 `contact.created/updated` 事件按 `(channel_id, external_contact_id)` 创建或更新 `support_contacts`，不自动合并跨渠道联系人。
- 企业身份验证：`POST /identity/enterprise/verify` 校验 ES256 JWS（iss 允许列表、aud、时间窗、jti 防重放、租户/工作空间、scope），成功建立 `source=enterprise_sso` 链接，最高 T2。
- Widget 身份验证：`POST /identity/widget/verify` 用 inbox 的 HMAC token 校验 `{identifier}.{timestamp}` 签名（±300s）与一次性 nonce，建立 `source=widget_hmac` 链接，最高 T1；token 以信封加密保存。
- T0–T3 判定：会话级读取 + 每次工具调用重校验；验证失败立即降级；T3 在 `0014` 之前一律 `IDENTITY_INSUFFICIENT`。
- 资源归属：企业凭证可携带 `resources` claim；ToolVersion 新增 `resource_param`，工具校验链第 5 步按 claim 包含关系判定，缺失或不匹配返回 `RESOURCE_NOT_OWNED`。
- 替换 `IdentityCheck` 端口实现：工具执行器改为调用真实身份服务；`0012` 之前依赖的 `ConservativeIdentityCheck` 仅保留给显式降级模式。
- 生命周期与撤销：管理员吊销链接；企业可用同密钥签名的撤销 JWT 失效该客户在该 Workspace 的全部链接；过期、篡改、重放、错误 audience 全部拒绝。
- 管理接口：身份配置（issuer/JWKS）、链接查询与吊销；内部解析契约 `POST /internal/v1/identity/resolve` 按 ADR-005 保持进程内实现。

## Capabilities

### New Capabilities

- `customer-identity`：联系人建立与身份绑定、企业 JWS 与 Widget HMAC 验证、T0–T3 判定、资源归属 claims、凭证防重放与撤销、身份配置管理。

### Modified Capabilities

- `support-adapter`：入站消息与联系人事件持久化 `support_contacts`，为身份绑定提供主体。
- `tool-execution`：校验链第 4/5 步接入真实身份服务；ToolVersion 增加 `resource_param` 以定位目标资源。

## Impact

- **代码**：新增 `modules/identity/`（jws/jwks、widget、service、repositories、router）；`tooling/executor.py` 改用真实身份端口；`support_adapter` 增加联系人落库；`worker` 与 `app.py` 注册依赖。
- **数据**：新增 `identity` schema 五张表；`support.support_contacts`；`tooling.tool_versions.resource_param`。
- **配置**：`IDENTITY_AUDIENCE`（默认 `ai-support-runtime`）、JWKS 超时/缓存与大小限制、Widget 时间窗。
- **接口**：新增公开验证端点、管理配置/链接端点、企业撤销端点；OpenAPI 与错误码映射同步。
- **文档**：事实源 §3.2/§3.3、§6、§12.2/§12.3/§12.4、§18/§19 M3 与 §20.9；ADR-006 已关闭。
- **前置依赖**：`0011`（执行链与出站端口）、ADR-006（已定）。
- **后续依赖**：`0014` 接入 T3 二次认证与审批；`0013` 统一出站后 JWKS 拉取自动切换。

## Out of Scope

- **不做 T3 / OTP**：二次认证与审批流属于 `0014`，本变更对 T3 返回 `IDENTITY_INSUFFICIENT`。
- **不做跨渠道联系人合并**：合并必须人工确认并审计，留到后续变更。
- **不做平台签发客户凭证**：ADR-006 明确由企业身份服务签发。
- **不做控制台身份管理页面**：延续 API-only 节奏。
- **不做身份数据导出与删除请求**：属于后续合规能力。
- **不改 Chatwoot 原生权限模型**：§6.6 的 Chatwoot user 映射不在本变更。
