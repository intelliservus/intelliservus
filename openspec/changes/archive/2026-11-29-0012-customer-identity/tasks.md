# Tasks

## 1. 数据与权限

- [x] 1.1 编写 `0019-identity-schema.sql`：`support_contacts`、`conversations.contact_id`、`identity` 五张表、`tool_versions.resource_param`、RLS 与索引。验证：应用迁移并新增测试断言唯一约束、联系人跨租户隔离与 `resource_param` 可写。
- [x] 1.2 编写 `0020-identity-permissions.sql`：`identity:read` / `identity:manage` 并回填角色，同步 `iam/permissions.py`。验证：权限测试断言角色权限点与 Down Migration。
- [x] 1.3 更新 `tests/support.py` TRUNCATE 列表与身份测试夹具（联系人、身份、链接、配置）。验证：既有 `uv run pytest` 全量通过。

## 2. 联系人与身份核心

- [x] 2.1 在 `NormalizedEvent` 增加 `sender_id`，消息与联系人事件处理按 `(channel_id, external_contact_id)` upsert `support_contacts` 并回写 `conversations.contact_id`。验证：测试覆盖首次入站、重复消息、`contact_updated`、缺失 sender 与跨租户隔离。
- [x] 2.2 新增 `modules/identity/repositories.py` 与 `service.py`：客户身份/链接 upsert、有效链接与最高等级查询、联系人解析（会话/渠道/平台 ID）。验证：仓储测试覆盖唯一约束、过期链接不计入、重复验证刷新时间。
- [x] 2.3 实现 `IdentityCheck` 端口：`check_identity` 按 T0–T3 判定（T3 返回不足），`check_ownership` 按链接凭证的 `resources` 判定；扩展端口上下文 `conversation_id`/`resource_ref`。验证：单测覆盖无绑定、等级不足、T2 通过、资源不在 claim、降级。

## 3. 企业凭证

- [x] 3.1 新增 `identity/jws.py` 与 `JwksCache`：仅 ES256、claims 顺序校验、`jti` 唯一、JWKS 经 `OutboundGateway` 拉取（https、5s、64KB、缓存 5 分钟、未知 `kid` 单次刷新）。验证：测试覆盖有效签名、篡改、过期、错误 aud/iss、重放 jti、缓存命中、轮换与不可达 fail-closed。
- [x] 3.2 新增身份配置端点 `GET/PUT /workspaces/{id}/identity-config`：issuer/JWKS 配置与 Widget 密钥录入（只写不回显），校验 https 与内网地址。验证：接口测试覆盖保存、非法 URL 400、跨租户 404/403、权限缺失 403。
- [x] 3.3 新增 `POST /identity/enterprise/verify`：定位联系人、验证凭证、写入凭证与 `enterprise_sso` 链接。验证：AC-ID-02 用例（过期/篡改/重放/错误 audience 全部 403）与 T2 链接建立、跨租户拒绝。
- [x] 3.4 新增 `POST /identity/enterprise/revoke`：同 issuer 撤销 JWT（`event=revoke`）使该客户在该 Workspace 的全部链接失效。验证：撤销后等级回落 T0、审计写入、错误签名拒绝。

## 4. Widget

- [x] 4.1 Widget 密钥管理：provisioning 尝试同步 inbox HMAC token，失败可由身份配置录入；密文存 `integration.secrets`（scope `widget_hmac`）。验证：测试断言密文不落明文、响应只返回掩码、吊销/缺失密钥 fail-closed。
- [x] 4.2 新增 `POST /identity/widget/verify`：校验 `{identifier}.{timestamp}` HMAC、±300s 时间窗与 nonce 唯一，建立 `widget_hmac` T1 链接。验证：测试覆盖有效签名、错误签名、超时、重放 nonce、未配置密钥。

## 5. 工具接入与归属

- [x] 5.1 ToolVersion 支持 `resource_param`：DTO、仓储、不可变版本与创建校验（要求归属时必须声明且字段存在于 Schema）。验证：接口测试覆盖声明、缺失、字段不存在与非归属工具可省略。
- [x] 5.2 工具执行器默认使用真实身份服务：链第 4/5 步接入，`resource_ref` 从 `resource_param` 取值，`conversation_id` 传入端口。验证：AC-ID-01 用例（T0/T1 访问受保护数据拒绝，T2 仅本人资源通过），并回归 `0011` 全部执行链测试。

## 6. 管理与审计

- [x] 6.1 新增 `GET /workspaces/{id}/identity-links` 与 `DELETE /workspaces/{id}/identity-links/{link_id}`：列表只返回来源、等级、有效期与状态；吊销立即生效。验证：接口测试覆盖列表、吊销、跨租户与权限。
- [x] 6.2 身份验证与撤销写审计（成功后 allow、失败/撤销 deny），`details` 不含凭证/签名/nonce 原文。验证：测试断言审计记录与日志中无敏感原文。

## 7. 契约、文档与回归

- [x] 7.1 更新 `packages/api-contracts/openapi.yaml` 并重新生成 `schema.d.ts`；同步事实源 §3.2/§3.3、§6、§12.3/§12.4、§18/§19 M3 与 §20.9。验证：`generate` 后 diff 仅含预期改动，`pnpm typecheck` 通过。
- [x] 7.2 全量回归：`uv run ruff check .`、`uv run mypy`、`uv run pytest`、`pnpm lint`、`pnpm typecheck`、`pnpm test`；端到端用例：Widget 建立 T1 → T2 企业验证 → 只读工具执行成功，T1 单独访问受保护工具被拒。验证：命令全部通过，AC-ID-01/02 对应测试通过。

## Workflow follow-up

- 审阅完成后运行 `openspec-archive-change 0012-customer-identity` 并同步主 specs。
- 归档后按用户指示提交；未明确要求时不要执行 git 写操作。
