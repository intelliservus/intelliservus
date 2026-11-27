# Tasks

## 1. 数据与权限

- [x] 1.1 新增迁移 `0008-agent-schema.sql`：建 `agent` schema、`agent.agents`（`UNIQUE (workspace_id, name)`、`draft_snapshot`、`active_version_id`）与 `agent.agent_versions`（`UNIQUE (agent_id, version_no)`），加不可变触发器、RLS，并给 `support.channels.default_agent_id` 补外键；验证：空库迁移成功、重复执行幂等，且版本行 UPDATE/DELETE 被数据库拒绝
- [x] 1.2 新增迁移 `0009-agent-permissions.sql`：插入 `agent:read` / `agent:manage` 并按角色名回填存量租户；验证：存量 `tenant_admin` 拿到 manage、`agent` 拿到 read
- [x] 1.3 在 `modules/agent_management/repositories.py` 实现 Agent 与版本读写，含 `SELECT ... FOR UPDATE` 取版本号；验证：pytest 覆盖名称唯一冲突、并发取号不重复、租户隔离

## 2. 快照与草稿

- [x] 2.1 实现快照规范化与 `checksum`（`sort_keys` + 紧凑分隔符 + `sha256:` 前缀）；验证：键序不同得到同一 `checksum`，篡改字段后重算不一致
- [x] 2.2 实现草稿 DTO 与合并校验：默认值补齐、`autonomy` 限定 `A0/A1/A2`、`instructions` 必填、未知字段拒绝；验证：非法输入返回 400 且草稿不变
- [x] 2.3 实现版本创建：冻结草稿、写入 `version_no`/`snapshot_json`/`checksum`/`created_by`；验证：创建后修改草稿不影响已有版本（AC-AGENT-01）

## 3. API 与契约

- [x] 3.1 实现 `GET/POST /workspaces/{id}/agents`、`GET/PATCH /agents/{id}`；验证：201/200/400/404/409 各有用例
- [x] 3.2 实现 `POST /agents/{id}/versions`、`GET /agents/{id}/versions`、`POST /agents/{id}/publish`、`POST /agents/{id}/rollback` 并写审计；验证：发布与回滚分别改变 `active_version_id`，历史版本不变（AC-AGENT-02）
- [x] 3.3 接入 `agent:read` / `agent:manage` 守卫并覆盖租户隔离、归档拒绝与拒绝审计；验证：跨租户 404、归档 Agent 发布 409、无权限 403
- [x] 3.4 扩展 `PATCH /channels/{id}` 支持 `default_agent_id`：必须同 Workspace、未归档且已有生效版本；验证：成功绑定、未发布 400、跨租户 404、归档 409
- [x] 3.5 扩展 `packages/api-contracts/openapi.yaml`（含新增 `GET /agents/{id}/versions`）并生成类型；验证：`pnpm --filter @intelliservus/api-contracts generate` 后 `git diff --exit-code` 通过

## 4. 集成验证与文档

- [x] 4.1 写发布/回滚的集成用例：发布 v1 → 修改草稿 → 创建 v2 → 回滚到 v1，断言生效版本、历史快照与 `checksum` 全程不变；验证：用例通过并覆盖 AC-AGENT-01/02
- [x] 4.2 回写文档：事实源 §19 M1 勾选、附录 B、§12.3 增加 `GET /agents/{id}/versions`、§20.9 完成记录；`openspec/project.md` 补充 Agent 模块边界；验证：`openspec validate 0006-agent-config-and-versioning --strict` 通过且 diff 齐全

## Workflow follow-up

- 全部任务完成并通过评审后归档变更，合并 `agent-management` 与 `channel-mapping` 增量到 `openspec/specs/`。
- 归档前确认 `0007-agent-runtime-a0` 的 proposal 已引用 `agent_versions.snapshot_json` 与 `channels.default_agent_id`。
