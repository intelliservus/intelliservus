# Design

## Context

`0014` 的 `AgentRunService` 直接 `mark_running` 并在无锁条件下写终态；`0015` 的接管通过 `cancel_active_for_conversation` 取消未完成 Run，但旧 Worker 仍可能随后写入。`agent_runs` 唯一约束只保证重复消息幂等（INV-04），不保证单会话单运行（INV-01）或过期写入拒绝（INV-03）。ADR-011 已定案租约 + fencing。

## Goals / Non-Goals

**Goals:**

- 同一会话最多一个 `running` Run；过期 Worker 的写入被数据库拒绝。
- 取消/接管与在途执行竞态有确定赢家；过期 Run 可回收且不自动重试。
- INV-01~05 有可重复的自动化测试。

**Non-Goals:**

- 分布式锁、跨实例配额、可恢复的模型调用、控制台页面。

## Decisions

### 1. 数据模型

`0027-run-fencing.sql`：

- `agent.agent_runs` 增加 `fencing_token bigint NOT NULL DEFAULT 0`、`lease_until timestamptz`、`locked_by text`。
- 部分唯一索引 `agent_runs_one_running ON agent.agent_runs (conversation_id) WHERE state = 'running'`。
- 索引 `agent_runs_lease_idx ON agent.agent_runs (lease_until) WHERE state = 'running'`。

迁移前置：若存量存在同会话多个 `running`，迁移会失败；迁移脚本打印提示，需先人工收敛（本地/CI 无存量）。

`0028-run-cancel-permission.sql`：`run:cancel`（tenant_admin、agent）。

### 2. 领取、心跳与终态写入

`AgentRunsRepository`：

- `claim(run_id) -> int | None`：`UPDATE ... SET state='running', locked_by=?, lease_until=now()+lease, fencing_token=fencing_token+1, started_at=now() WHERE id=? AND state='queued' RETURNING fencing_token`。唯一索引冲突捕获 `UniqueViolation` → 返回 None。
- `renew_lease(run_id, token) -> bool`：token 匹配才续租。
- `mark_succeeded/mark_failed/set_tool_calls` 接受 `token`，SQL 带 `AND fencing_token = ?`，影响 0 行抛 `StaleRunWrite`。
- `cancel(run_id) -> bool`：`state IN ('queued','running','awaiting_tool','awaiting_confirmation')` → `cancelled`，token+1。
- `cancel_active_for_conversation` 同样 token+1。
- `reclaim_expired()`：`state='running' AND lease_until < now()` → `failed`、`RUN_TIMEOUT`、token+1，返回数量。

`AgentRunService`：

- 创建 Run 后调用 `claim`；返回 None（已被领取/并发）时记录跳过。
- 以 `asyncio.create_task` 启动心跳（每 10 秒 `renew_lease`），执行结束/异常时取消任务。
- 所有终态写入使用 token；捕获 `StaleRunWrite` → 记录 `RUN_STALE_WRITE`，跳过草稿/发送，返回 `stale`。
- 重复事件处理：仅当既有 Run 为 `queued` 时尝试 claim；`running`/终态直接跳过。

### 3. 取消、接管与回收

- `POST /agent-runs/{id}/cancel`（`run:cancel`）：校验租户归属，调用 `cancel`，写审计；已终态返回 409。
- 接管（`0015`）：`cancel_active_for_conversation` 已递增 token；会话 CAS 不变。
- Worker 启动时调用 `reclaim_expired()`；运行循环每 60 秒空闲时再调用一次（`worker._reclaim_runs`），记录 `RUN_RECLAIMED` 告警。会话按既有策略保持/进入 `error`，不创建新 Run。

### 4. INV-05 静态检查

`tests/test_cas_architecture.py`：扫描 `src/saas_api/**/*.py` 字符串中的 `UPDATE agent.agent_runs` 与 `UPDATE support.conversations`；每处 SQL 必须包含 `fencing_token`、`state_version` 或 `handoff_status` 条件，除白名单（迁移、纯状态初始化）。失败信息给出文件与片段。

### 5. INV 用例

- INV-01：同一会话 50 条消息并发处理（调用服务/仓储，不依赖网络），断言 `count(running) ≤ 1` 且没有唯一索引异常泄漏。
- INV-02：接管与 Run 完成竞态：先取消再让旧 token 写终态，断言被拒且无草稿/发送；反向顺序断言接管后无发送。
- INV-03：领取后不续租，手工把 `lease_until` 置为过去并模拟接管（token+1），旧 token 写入失败、新 token 成功。
- INV-04：重复投递/并发同一消息，断言唯一 Run 与一次有效执行。
- INV-05：静态检查 + 两会话状态并发 CAS 只一个成功。

## Risks / Trade-offs

- **部分唯一索引与等待中的 Run**：第二个 Run 领取失败后保持 `queued`，由 outbox 重试；需确保重试不会造成事件死信（记录并跳过）。
- **心跳与图执行**：心跳任务在同一进程；进程死亡则租约自然过期，符合设计。
- **KING 取消与发送竞态**：发送门禁在 `0014` 已用 `state_version` CAS；Run 取消后 token 变化，草稿创建被拦截。
- **迁移前置数据**：存量多 running 会阻止迁移；脚本注明人工收敛步骤。
- **静态检查误报**：白名单仅限迁移与显式初始化；新增写路径必须带条件或加入审计说明。

## Migration Plan

1. 应用 `0027`/`0028`；若索引创建失败，先人工把多余 `running` Run 置为 `failed`/`RUN_TIMEOUT` 后重跑。
2. 部署后新 Run 才使用租约；存量 `running` Run 由启动回收置失败。
3. 回滚：停用取消端点，回滚迁移；运行中的 Run 仍可按旧路径完成。
