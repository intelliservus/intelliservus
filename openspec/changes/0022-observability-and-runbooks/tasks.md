# Tasks

## 1. 数据与迁移

- [x] 1.1 新增 `0029-run-trace-links.sql`：`agent.reply_drafts.outbound_message_id` 外键、`integration.outbox_events` 的 `agent.run.requested` 消息索引。验证：迁移可上/下滚，旧数据兼容。
- [x] 1.2 发送成功后把 `support.messages.id` 写回 `reply_drafts.outbound_message_id`。验证：发送测试断言字段被写入。

## 2. 读模型与接口

- [x] 2.1 在 `support_adapter`、`model_gateway`、`tooling`、`agent_runtime` 增加只读查询方法。验证：单测覆盖有/无记录两种情形。
- [x] 2.2 新增 `GET /agent-runs/{id}/trace`（`run:read`），服务层组合各段。验证：集成测试断言完整链路与跨租户 404。
- [x] 2.3 更新 `packages/api-contracts/openapi.yaml` 并生成类型。验证：`generate` 后 diff 干净、`pnpm typecheck` 通过。

## 3. 审计查询

- [x] 3.1 新增 `0030-audit-log-query-index.sql`：`audit.audit_logs (created_at DESC, id DESC)` 索引，支撑平台全量 cursor 查询。验证：迁移可上/下滚。
- [x] 3.2 新增 `audit/repositories.py`、`log_service.py`、`router.py`：`GET /audit-logs`（`audit:read`），cursor + limit、过滤与租户隔离。验证：接口测试覆盖分页、过滤、跨租户与非法 cursor。
- [x] 3.3 更新 OpenAPI 与 `schema.d.ts`。验证：`generate` 后 diff 干净、`pnpm typecheck` 通过。

## 4. 文档与验收

- [x] 4.1 更新事实源 §4.3、§12.3、§13.1 实现注、§19 M2 与 `openspec/specs/observability/spec.md`。验证：`openspec validate --strict` 通过。
- [x] 4.2 AC-OBS-01 验收：以真实 Run 演示 Webhook→Run→模型→检索→工具→发送各段可还原。验证：集成测试输出留存。

## 5. 后续（M7）

- [ ] 5.1 OpenTelemetry / Langfuse 导出与指标看板。
- [ ] 5.2 告警规则与运维手册。
