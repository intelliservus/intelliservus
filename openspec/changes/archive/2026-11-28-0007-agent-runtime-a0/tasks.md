# Tasks

## 1. 数据与触发

- [x] 1.1 新增迁移 `0010-agent-runs.sql`：建 `agent.agent_runs`（状态枚举、`output_draft`、模型与 token 用量、`trace_id`、裁剪标记、`UNIQUE (input_message_id, agent_version_id)`）、RLS 与 `saas_app` 授权；验证：空库迁移成功、重复执行幂等，重复插入被唯一约束拒绝
- [x] 1.2 新增迁移 `0011-run-permissions.sql`：插入 `run:read` 并回填存量 `tenant_admin` / `agent` 角色；验证：存量角色拿到读取权限
- [x] 1.3 让 `MappingResolver` 返回 `default_agent_id`，并在 `SupportAdapterService` 发布入站消息后按绑定情况投递 `agent.run.requested`；验证：有绑定投递一次、无绑定不投递、重复消息不重复投递

## 2. 运行时

- [x] 2.1 实现 `ModelClient` 协议、Anthropic Messages 实现与配置（`MODEL_*`），无凭据时抛 `ModelUnavailable` 且不发请求；验证：配置缺失、超时、4xx/5xx 的错误映射与假客户端可注入
- [x] 2.2 实现 LangGraph `StateGraph`（prepare → generate → finalize）、§7.3 预算裁剪与 §7.7 数据块包裹；验证：超长历史按最早消息裁剪并记录标记，注入文本只出现在数据块内
- [x] 2.3 实现 Run 仓储与服务：幂等插入、`queued → running → succeeded|failed` 迁移、终态写回草稿或错误码；验证：重复触发不产生第二个 Run，终态字段完整
- [x] 2.4 在 Worker 中分派 `agent.run.requested`，执行图并把事件标记完成；验证：事件完成后 Run 处于终态，worker 日志不含消息正文

## 3. API 与契约

- [x] 3.1 实现 `GET /agent-runs/{id}` 并接入 `run:read`；验证：返回状态/版本/草稿/错误码，跨租户 404，无权限 403
- [x] 3.2 扩展 `packages/api-contracts/openapi.yaml` 并生成类型；验证：`pnpm --filter @intelliservus/api-contracts generate` 后 `git diff --exit-code` 通过

## 4. 验证与文档

- [x] 4.1 集成测试：种子消息 + 绑定已发布 Agent + 假模型 → Run `succeeded` 且有草稿；断言没有任何出站调用，`support.conversations` 未被修改
- [x] 4.2 降级测试：无凭据与模型超时两种情况下 Run 为 `failed` / `MODEL_UNAVAILABLE`，`output_draft` 为空
- [x] 4.3 建立最小 A0 回归夹具（≥20 例，假模型）：覆盖有/无 Agent、无已发布版本、空历史、超长历史、注入文本、模型失败；验证：`uv run pytest tests/runtime` 全绿
- [x] 4.4 回写文档：事实源 §19 M2 勾选「A0 影子模式产生建议但不发送」与「Run 全链路可追溯」、附录 B、§12.3 增加 `GET /agent-runs/{id}`、§20.9 完成记录；`openspec/project.md` 补充 `agent_runtime` 模块与 `MODEL_*` 配置；验证：`openspec validate 0007-agent-runtime-a0 --strict` 通过

## Workflow follow-up

- 全部任务完成并通过评审后归档变更，合并 `agent-runtime` 与 `support-adapter` 增量到 `openspec/specs/`。
- 归档前确认 `0010-model-gateway` 的 proposal 已引用 `ModelClient` 协议与 `MODEL_*` 配置。
