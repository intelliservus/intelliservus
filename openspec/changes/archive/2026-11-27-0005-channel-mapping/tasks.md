# Tasks

## 1. 数据与权限

- [x] 1.1 新增迁移 `0006-channel-mapping-schema.sql`：建 `support.chatwoot_mappings`（`workspace_id` 唯一、`account_id` 唯一且可空、状态与步骤列）、`support.channels`（`UNIQUE (workspace_id, inbox_id)`、`default_agent_id` 可空）、`integration.secrets`（`UNIQUE (scope, ref_key)`），并加 RLS 与 `saas_app` 授权；验证：空库迁移成功、重复执行幂等
- [x] 1.2 新增迁移 `0007-channel-permissions.sql`：插入 `channel:read` / `channel:manage`，并按角色名回填存量租户的 `role_permissions`；验证：存量 `tenant_admin` 拿到 manage、`agent` 拿到 read
- [x] 1.3 在 `modules/channel_mapping/repositories.py` 实现映射、渠道与密钥的读写；验证：pytest 覆盖唯一冲突、租户隔离与 `account_id` 空值语义

## 2. 密钥与客户端

- [x] 2.1 实现 `SecretStore`：AES-GCM 加解密、AAD 绑定 `scope:ref_key`、`SECRET_ENCRYPTION_KEY` 长度校验；验证：加解密往返、密文篡改与 AAD 不匹配均失败
- [x] 2.2 实现 `ChatwootClient`：Platform API（Account/User/AccountUser）与 Account API（Inbox/Webhook/Messages 读取），错误归类为 `not_found`/`unauthorized`/`invalid`/`transient`，关闭重定向且不自动重试 POST；验证：httpx mock 传输覆盖四类错误
- [x] 2.3 配置新增 `CHATWOOT_BASE_URL`、`CHATWOOT_PLATFORM_TOKEN`、`SECRET_ENCRYPTION_KEY` 并做启动校验；验证：缺失或非法配置时报错，`test_config.py` 覆盖

## 3. 开通与登记

- [x] 3.1 实现开通编排：先落 `provisioning` 映射行，按 `account → user → account_user → inbox → webhook` 推进并在每步持久化外部 ID；验证：中断在 user 后重入时复用 Account，不新建第二个
- [x] 3.2 实现失败分类与重试：写入 `sync_failed` / `next_retry_at` 并投递 `mapping.provision` outbox 事件，Platform API 404 置 `unavailable`；验证：5xx、429、404 三类分别进入退避重试与人工分支
- [x] 3.3 实现手工登记分支（方案 C）：校验 Account 存在且未被占用，建立 `active` 映射与渠道；验证：成功、已占用 409、不存在 400
- [x] 3.4 开通成功后把 Webhook secret 写入 `integration.secrets`；验证：可用 SecretStore 解出并验签，日志与响应中不含明文

## 4. API 与契约

- [x] 4.1 实现 `GET/POST /workspaces/{id}/channels` 与 `PATCH /channels/{id}`，`POST` 支持 `mode = provision | register`；验证：201/200/400/409 各有用例
- [x] 4.2 接入 `channel:read` / `channel:manage` 守卫并覆盖租户隔离；验证：跨租户读取被拒、平台角色可跨租户操作、拒绝写审计
- [x] 4.3 扩展 `packages/api-contracts/openapi.yaml` 并生成类型；验证：`pnpm --filter @intelliservus/api-contracts generate` 后 `git diff --exit-code` 通过

## 5. 解析与回填

- [x] 5.1 实现 `MappingResolver`：inbox 精确匹配、无 inbox 时解析到 tenant/workspace、未映射返回 `Unresolved`；验证：三个场景各有用例，且 payload 中的伪造租户字段被忽略
- [x] 5.2 实现 Worker 的 `mapping.backfill` 处理：把范围内 `pending_mapping` 事件重新入队且幂等；验证：回填后事件离开待映射状态，重复触发不产生重复处理，范围外事件不受影响
- [x] 5.3 验签改为按 `account_id` 读取密钥（应用角色读取、`saas_ingress` 不加 SELECT），env secret 作兜底并支持新旧双密钥；验证：账户级密钥验签成功、旧密钥在窗口内仍有效、Ingress 角色仍无 SELECT

## 6. 集成验证与文档

- [x] 6.1 用真实 Chatwoot 实例验证：开通 Account/Inbox/Webhook → 发送客户消息 → 事件从 `pending_mapping` 变为已发布；验证：记录一次完整运行的查询结果
- [x] 6.2 回写文档：事实源 §19 M1 与附录 B、§20.9 完成记录、`openspec/project.md` 配置项，并在 ADR-012 补充密码策略结论；验证：`openspec validate 0005-channel-mapping --strict` 通过且 diff 中各项齐全

## Workflow follow-up

- 全部任务完成并通过评审后归档变更，合并 `channel-mapping` 增量到 `openspec/specs/`。
- 归档前确认 `0006-agent-config-and-versioning` 的 proposal 已引用 `channels.default_agent_id` 与现有渠道 API。
