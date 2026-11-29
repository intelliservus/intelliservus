# Proposal

## Why

`0014`/`0015` 用会话 `state_version` CAS 保护发送与接管，但 `agent_runs` 没有租约与 fencing：Worker 进程死亡后 Run 卡死，接管/取消与在途 Run 完成之间存在竞态，INV-01~05 无法自动化验收。ADR-011 已定案采用租约 + fencing token，本变更据此收口并发不变量。

## What Changes

- `agent_runs` 增加 `fencing_token`、`lease_until`、`locked_by`；部分唯一索引保证同一会话最多一个 `running` Run。
- Worker 领取 Run 时写租约并递增 token；执行期间每 10 秒心跳续租；续租失败立即停止。
- 所有 Run 终态与工具摘要写入必须带 `fencing_token`；不匹配时记录 `RUN_STALE_WRITE` 并放弃后续副作用（草稿/发送）。
- 取消 API `POST /agent-runs/{id}/cancel`（`run:cancel`）；接管/取消在同一事务内取消未完成 Run 并递增 token。
- 过期回收：租约过期的 `running` Run 置为 `failed`、`RUN_TIMEOUT`、token+1，不自动重试。
- INV-01~05 自动化：50 并发消息、接管/完成竞态、暂停 Worker 后接管、重复投递、CAS 静态检查与并发更新。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `agent-runtime`：Run 租约/心跳、fencing 写入、取消、过期回收与并发不变量。

## Impact

- **代码**：`agent_runtime` 仓储与服务、worker 启动回收、handoff 取消逻辑、取消路由；新增架构静态检查测试与 INV 用例。
- **数据**：`agent_runs` 三个字段与部分唯一索引；`run:cancel` 权限。
- **配置**：租约时长与心跳间隔（默认 60s/10s）。
- **接口**：新增取消端点；OpenAPI 与错误码映射同步。
- **文档**：事实源 §4.2/§4.5、§7.5、§12.3、§18/§19 M2/M4、§20.9。
- **前置依赖**：`0014`、`0015`、ADR-011（已定）。
- **后续依赖**：`0017` 评测门禁可使用稳定并发语义。

## Out of Scope

- **不做分布式锁/跨资源配额**：仍为单实例数据库 CAS + fencing；全局配额属于 `0021`。
- **不做可恢复的模型调用**：过期 Run 直接失败并交由会话策略处理。
- **不做控制台取消页面**：仅 API。
