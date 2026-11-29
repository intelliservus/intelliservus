# Tasks

## 1. 数据与权限

- [x] 1.1 编写 `0025-handoff-schema.sql`：`conversations.handoff_status`、`support.handoffs`、`support.offline_messages`、`tenant.workspace_handoff_settings`，含 RLS、索引与保留字段。验证：迁移应用/回滚，schema 测试断言默认值与唯一约束。
- [x] 1.2 编写 `0026-handoff-permissions.sql`：`handoff:read` / `handoff:manage`，同步 `iam/permissions.py`。验证：权限测试。

## 2. 接管

- [x] 2.1 新增 `handoff/hours.py` 与配置 API：时区、每周时段、节假日、手动离线、恢复策略、团队/客服 ID；无配置默认在线。验证：时段/节假日/手动开关/非法时区用例。
- [x] 2.2 新增 `handoff/service.py` 与触发 API：CAS 进入 `pending_handoff`、创建 Handoff、取消未完成 Run、写入 outbox；重复接管幂等。验证：并发触发只创建一个 Handoff，审计写入。
- [x] 2.3 新增 `channel_mapping/handoff_sync.py` 与 worker `handoff.sync` 处理：标签、open 状态、摘要 note、可选分配；成功迁 `awaiting_human`，失败退避重试。验证：成功/未配置分配/上游错误路径。
- [x] 2.4 反向同步：解析 `conversation_updated`/`status_changed` 的 assignee/status，人工接起 → `human_processing`，关闭按恢复策略；入站消息在人工状态下不创建 Run。验证：assignee user/bot、resolved/closed、resume_ai/stay_silent、重复投递。
- [x] 2.5 发送门禁阻断集合扩展到全部人工状态。验证：`human_closed`/`resolved`/`closed` 下确认草稿返回冲突且不发送。

## 3. 运行时触发与离线

- [x] 3.1 在 Run 结束后评估确定性规则（无依据、身份不足、高风险、连续工具失败、客户明确要求），命中则接管并跳过草稿。验证：各规则用例与未命中回归。
- [x] 3.2 新增 `offline_messages` 服务与列表/认领/关闭 API，认领 CAS，30 天保留过滤。验证：离线记录、重复认领冲突、跨租户拒绝。
- [x] 3.3 离线流程集成：离线时接管/业务请求返回离线提示并创建留言；在线时不创建。验证：工作时间内外、手动离线。

## 4. 契约、文档与回归

- [x] 4.1 更新 `packages/api-contracts/openapi.yaml` 并重新生成 `schema.d.ts`；同步事实源 §4.1、§10、§12.3/§12.4、§18、§19 M4、§20.9。验证：生成 diff 仅预期改动，`pnpm typecheck`。
- [x] 4.2 全量回归：`ruff`、`mypy`、`pytest`、`pnpm lint/typecheck/test`；端到端：AI 触发接管 → Chatwoot 同步（假上游）→ 人工接起 → 关闭 → 恢复策略；离线时段留言 → 认领。验证：命令全部通过。

## Workflow follow-up

- 审阅完成后运行 `openspec-archive-change 0015-handoff-and-offline` 并同步主 specs。
- 归档后按用户指示提交；未明确要求时不要执行 git 写操作。
