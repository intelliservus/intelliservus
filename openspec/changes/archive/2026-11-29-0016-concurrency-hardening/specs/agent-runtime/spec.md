# Spec Delta

## ADDED Requirements

### Requirement: Run 租约与心跳

系统 SHALL 在领取 Run 时写入租约（默认 60 秒）并递增 `fencing_token`；执行期间 MUST 每 10 秒续租。续租失败（token 不匹配或 Run 已取消）时 MUST 立即停止执行且不写终态。

#### Scenario: 正常领取

- **WHEN** Worker 领取 `queued` Run
- **THEN** Run 进入 `running`、写入 `locked_by`/`lease_until`
- **AND** `fencing_token` 递增并返回给执行者

#### Scenario: 心跳续租

- **WHEN** 执行时间超过租约
- **THEN** 每 10 秒续租
- **AND** 续租使用当前 `fencing_token`

#### Scenario: 续租失败

- **WHEN** Run 已被接管或取消
- **THEN** 心跳停止
- **AND** 执行者放弃后续写入

### Requirement: Fencing 写入

系统 MUST 在所有 Run 终态与工具摘要写入中带 `fencing_token` 条件；影响 0 行时 MUST 记录 `RUN_STALE_WRITE` 并放弃草稿、审批与发送等副作用。

#### Scenario: 过期写入被拒

- **WHEN** 旧执行者在接管后尝试写 `succeeded`
- **THEN** 更新影响 0 行
- **AND** 记录 `RUN_STALE_WRITE`
- **AND** 不产生草稿或公开回复

#### Scenario: 当前执行者写入

- **WHEN** token 匹配
- **THEN** 终态正常写入

### Requirement: 单会话单运行

系统 MUST 保证同一会话任意时刻最多一个 `running` Run；并发领取 MUST 由数据库约束拒绝多余执行。

#### Scenario: 并发领取

- **WHEN** 同一会话的两个 Run 同时被领取
- **THEN** 只有一个进入 `running`
- **AND** 另一个保持 `queued` 或按竞态策略处理

### Requirement: 取消与接管

系统 SHALL 提供 `POST /agent-runs/{id}/cancel`（`run:cancel`）；取消与接管 MUST 在同一事务内取消未完成 Run、递增 `fencing_token` 并写审计。取消后 MUST NOT 产生公开回复。

#### Scenario: 主动取消

- **WHEN** 有权限的调用者取消运行中的 Run
- **THEN** Run 进入 `cancelled`
- **AND** 在途执行者的写入被 fencing 拒绝

#### Scenario: 接管取消

- **WHEN** 会话被接管
- **THEN** 未完成 Run 被取消且 token 递增
- **AND** 接管后无 AI 公开回复

### Requirement: 过期 Run 回收

系统 SHALL 在 Worker 启动与周期任务中回收 `lease_until` 已过期的 `running` Run：置为 `failed`、错误码 `RUN_TIMEOUT`、`fencing_token+1`；MUST NOT 自动重试。

#### Scenario: 回收卡死 Run

- **WHEN** Run 的租约过期且仍为 `running`
- **THEN** 回收为 `failed`/`RUN_TIMEOUT`
- **AND** 通知会话按策略进入 `error` 或接管

#### Scenario: 不自动重试

- **WHEN** Run 因租约过期失败
- **THEN** 不创建新的 Run
- **AND** 由客户新消息或人工处理推进

### Requirement: 并发不变量测试

系统 MUST 以自动化测试覆盖 INV-01~05：50 并发消息、接管与完成竞态、暂停 Worker 后租约接管、重复投递、状态迁移 CAS 静态检查与并发更新。

#### Scenario: INV-01

- **WHEN** 同一会话并发注入 50 条消息
- **THEN** `count(running) ≤ 1`

#### Scenario: INV-03

- **WHEN** 暂停执行者并让租约过期后被接管
- **THEN** 旧执行者的写入被拒
- **AND** 新执行者写入成功

#### Scenario: INV-05

- **WHEN** 静态扫描 `agent_runs`/`conversations` 的 UPDATE
- **THEN** 必须包含 fencing 或 state_version 条件
- **AND** 并发更新测试只允许一个成功
