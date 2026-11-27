# Design

## Context

见 `proposal.md`。影响实现的现状：

- `0005` 已建 `support.channels` 并预留 `default_agent_id`（无外键），渠道 API 与本租户解析已就绪。
- `0003` 的 `tenant_context` + RLS、权限点机制（`iam.permissions` + 角色回填）与 `audit_logs` 可直接复用。
- Runtime（`0007`）尚未实现，因此快照只需满足"运行时可固定版本"，不需要实现执行语义。

## Goals / Non-Goals

**Goals:**

- 版本不可变是数据库层面的约束，不依赖任何调用方自觉。
- 发布/回滚只移动指针，历史快照与历史引用永远可复现。
- 快照结构可增量演进：后续能力填充预留字段时不需要重建表或重写历史版本。

**Non-Goals:**

- 不做评测门禁、自治执行、Agent Bot 绑定与控制台页面。

## Decisions

### D1. 数据模型

```text
agent.agents
  id, tenant_id, workspace_id, name, status(active|archived)
  draft_snapshot jsonb, active_version_id uuid
  UNIQUE (workspace_id, name)

agent.agent_versions
  id, agent_id FK, tenant_id, workspace_id
  version_no int, snapshot_json jsonb, checksum text, created_by uuid
  UNIQUE (agent_id, version_no)
```

- `active_version_id` 通过 `ALTER TABLE ... ADD FOREIGN KEY` 指向 `agent_versions`（循环引用，分两步建）。
- `agent_versions` 建 `BEFORE UPDATE OR DELETE` 触发器直接 `RAISE EXCEPTION`，实现 AC-AGENT-01 的结构性保障。
- 因为存在不可变触发器，Agent 不提供删除，只用 `status = archived`；也不建级联删除路径。
- 两表启用与 `0004` 相同的 `tenant_isolation` RLS。

### D2. 快照结构（`schema_version = 1`）

```json
{
  "schemaVersion": 1,
  "instructions": "string",
  "sop": "string|null",
  "model": {"provider": null, "name": null, "temperature": 0.2, "maxTokens": 1024},
  "autonomy": "A0",
  "handoffPolicy": {"timeoutMinutes": 30, "offlineMessage": null},
  "knowledgeBaseVersionId": null,
  "toolVersionIds": [],
  "identityPolicyVersion": null,
  "evaluationReportId": null
}
```

- 当前只有 `instructions` 必填，`autonomy` 限定 `A0/A1/A2`；其余字段允许空值。
- `knowledgeBaseVersionId` / `toolVersionIds` / `identityPolicyVersion` / `evaluationReportId` 是**预留引用**，由 `0008`/`0011`/`0012`/`0017` 落地后开始校验；`model` 在 `0010` 之前只做形状校验。
- 这是对 `§3.4` 的显式分期：快照字段一次定义完整，约束随能力增量收紧。

### D3. 规范化与 `checksum`

`canonical_json = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`，`checksum = "sha256:" + sha256(canonical_json).hexdigest()`。

- 草稿写入时先补齐默认值再规范化，避免"缺字段"与"显式 null"产生两个 `checksum`。
- 读取版本时重算并与存储值比对，可在测试与排障中验证未被篡改。

### D4. 版本号分配与并发

创建版本时先 `SELECT ... FROM agent.agents WHERE id = %s FOR UPDATE` 锁住 Agent 行，再取 `max(version_no) + 1` 插入；`UNIQUE (agent_id, version_no)` 作为兜底。这样并发创建不会产生重复版本号，也不会因为重试而跳号。

### D5. 发布与回滚

- 两个端点都只更新 `active_version_id`，但语义与审计动作不同：`publish` 用于首次或常规切换，`rollback` 用于回退。
- 目标版本必须属于该 Agent；`rollback` 不强制目标更旧（允许"回滚"到更新的版本，语义由调用方决定），但必须已存在。
- 发布前只做快照完整性校验（`checksum` 可重算、`schema_version` 已知）；评测门禁在 `0017` 接入，届时在本函数前插入 gate 检查。
- 已归档 Agent 拒绝创建版本与发布（409）。

### D6. 渠道绑定默认 Agent

`PATCH /channels/{id}` 请求体新增 `default_agent_id`：

- 在租户作用域内读取 Agent，必须属于同一 workspace、`status = active` 且 `active_version_id` 非空。
- 跨租户/跨 workspace 一律 404；未发布 400；已归档 409。
- `support.channels.default_agent_id` 补外键 `REFERENCES agent.agents(id) ON DELETE SET NULL`；因为 Agent 不会删除，该分支仅作保险。
- 绑定本身不触发版本切换；`0007` 读取时以渠道的 `default_agent_id` → Agent 的 `active_version_id` 解析。

### D7. 权限与 API

- 权限点：`agent:read`（GET）、`agent:manage`（POST/PATCH/versions/publish/rollback）。
- 角色：`tenant_admin` 两者；`agent` 角色只有 `agent:read`；平台角色两者。
- 端点按 `§12.3`，并新增 `GET /agents/{id}/versions`（回滚入口需要版本列表），在本次一并回写事实源。
- 全部错误码复用现有目录：`PARAM_INVALID`、`RESOURCE_CONFLICT`、`RESOURCE_NOT_FOUND`、`AUTH_FORBIDDEN`。

## Risks / Trade-offs

- [不可变触发器会阻止任何清理] → Agent 只归档不删除；租户删除路径不级联到 `agent` 表，文档写明清理需停机脚本临时禁用触发器。
- [快照结构演进] → `schema_version` 只增不改语义；新增字段时给旧版本补默认值在读取侧完成，不重写历史行。
- [并发创建版本] → Agent 行锁 + 唯一约束；失败重试不会跳号。
- [发布无评测门禁] → 明确留到 `0017`；在此之前通过权限与审计约束发布行为。
- [渠道绑定已归档 Agent] → 绑定校验时拒绝；历史绑定在 Agent 归档后仍保留，`0007` 需在运行前再次检查状态。

## Migration Plan

1. `0008-agent-schema.sql`：建 `agent` schema 与两表、触发器、RLS、`channels.default_agent_id` 外键、授权。
2. `0009-agent-permissions.sql`：插入 `agent:read` / `agent:manage` 并回填存量角色。
3. 部署顺序：迁移 → `saas-api`；`0007` 未上线前没有运行时会读取快照，可安全先行。
4. 回滚：按 down migration 删表与外键；已产生的版本快照随表删除（仅限未投产环境）。
5. 配置：无新增环境变量。

## Open Questions

- 评测门禁接入后，`publish` 是否需要同时记录 `evaluationReportId`：留到 `0017` 决定。
- Agent 快照中的 `model` 字段是否需要与 `0010` 的模型配置共用 Schema：届时以 `0010` 为准，必要时提升 `schema_version`。
