# Tasks

## 1. 数据与权限

- [x] 1.1 编写 `0027-run-fencing.sql`：`agent_runs` 增加 `fencing_token`/`lease_until`/`locked_by`、单会话单 running 部分唯一索引与租约索引；编写 `0028-run-cancel-permission.sql`。验证：迁移应用/回滚，索引冲突用例。
- [x] 1.2 更新 `iam/permissions.py` 与 `tests/support.py` 夹具。验证：权限测试与既有套件通过。

## 2. 租约、Fencing 与取消

- [x] 2.1 改造 `AgentRunsRepository`：`claim`、`renew_lease`、带 token 的终态写入（`StaleRunWrite`）、`cancel`、`cancel_active_for_conversation` 递增 token、`reclaim_expired`。验证：仓储测试覆盖领取竞争、过期写入拒绝、回收。
- [x] 2.2 改造 `AgentRunService`：claim 成功后启动 10s 心跳、终态写入带 token、`StaleRunWrite` 记录 `RUN_STALE_WRITE` 且跳过草稿/发送；重复事件仅 claim `queued`。验证：心跳续租、token 失效、重复事件用例。
- [x] 2.3 新增 `POST /agent-runs/{id}/cancel`（`run:cancel`）与审计；接管路径确认 token 递增。验证：取消后旧执行写入被拒，已终态返回 409。
- [x] 2.4 Worker 启动与周期回收过期 Run（`RUN_TIMEOUT`、token+1、不重试）。验证：租约过期回收、会话策略不变。

## 3. 并发不变量

- [x] 3.1 INV-01/INV-02：50 并发消息单运行；接管与完成竞态下无公开回复。验证：并发测试稳定通过。
- [x] 3.2 INV-03：暂停执行者、租约过期后接管，旧 token 写入失败、新 token 成功。验证：`RUN_STALE_WRITE` 审计。
- [x] 3.3 INV-04：重复投递与并发同一消息只产生一个有效 Run/执行。验证：唯一约束与执行次数断言。
- [x] 3.4 INV-05：新增 CAS 静态检查（`agent_runs`/`conversations` 的 UPDATE 必须带 fencing/state_version 条件）+ 并发状态更新测试。验证：人为去掉条件可被检出。

## 4. 契约、文档与回归

- [x] 4.1 更新 `packages/api-contracts/openapi.yaml` 并重新生成 `schema.d.ts`；同步事实源 §4.2/§4.5、§7.5、§12.3、§18/§19 M2/M4、§20.9。验证：生成 diff 仅预期改动，`pnpm typecheck`。
- [x] 4.2 全量回归：`ruff`、`mypy`、`pytest`、`pnpm lint/typecheck/test`。验证：全部通过，INV 用例纳入套件。

## Workflow follow-up

- 审阅完成后运行 `openspec-archive-change 0016-concurrency-hardening` 并同步主 specs。
- 归档后按用户指示提交；未明确要求时不要执行 git 写操作。
