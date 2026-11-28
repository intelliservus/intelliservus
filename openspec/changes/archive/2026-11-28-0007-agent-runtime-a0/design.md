# Design

## Context

见 `proposal.md` 与 ADR-005。影响实现的现状：

- `0004` 的 Worker 已支持多事件类型分派，`0005` 的解析结果包含渠道，`0006` 的版本快照不可变并按 `schema_version` 演进。
- 运行时只读 `support.messages` / `support.conversations` / `support.support_events`，不写这些表（ADR-005 数据边界）。
- 事实源 §7.3 的预算与 §7.7 的隔离是硬约束；§4.2 的领取/续租/fencing 依赖 ADR-011（仍待定），A0 不引入。

## Goals / Non-Goals

**Goals:**

- 一条入站消息能稳定产生一次 Run，并留下可追溯的版本、模型、token 与耗时。
- 模型不可用时行为确定：Run 失败、无草稿、无发送。
- LangGraph 图的结构在 `0011` 加入工具意图时可以直接扩展，而不是重写。

**Non-Goals:**

- 不实现发送、接管、会话状态迁移、工具、检索、并发租约与 fencing。

## Decisions

### D1. `agent.agent_runs` 数据模型

| 字段 | 说明 |
|---|---|
| `id, tenant_id, workspace_id, conversation_id, channel_id` | 定位与隔离 |
| `input_message_id, agent_id, agent_version_id` | 输入与版本固定 |
| `state` | `queued`/`running`/`succeeded`/`failed`/`cancelled`/`superseded` |
| `output_draft` | A0 建议文本（成功时非空） |
| `error_code` | 失败码，A0 至少覆盖 `MODEL_UNAVAILABLE` |
| `model, input_tokens, output_tokens, started_at, finished_at` | 追溯与用量 |
| `trace_id, context_truncated, truncated_messages` | 链路与预算证据 |

`UNIQUE (input_message_id, agent_version_id)` 是幂等的基础；RLS 与 `0006` 相同。会话表不改——`ai_status`/`handoff_status` 留给 `0014`/`0015`。

### D2. 触发点与事件

`MappingResolver` 的返回值增加可空的 `default_agent_id`（解析时从 `support.channels` 读取）。`SupportAdapterService.process` 在**业务幂等领取成功**且消息已发布后：

- 若 `default_agent_id` 为空 → 不投递；
- 否则在同一事务内投递 `agent.run.requested`，payload 只放标识：`support_event_id`、`message_id`、`conversation_id`、`channel_id`、`agent_id`；租户与 workspace 用 outbox 信封自带的列。

这样"重复消息不产生第二个 Run"由 `message_processing_records` 的幂等在源头保证，Run 侧再用唯一约束兜底。

### D3. LangGraph 编排

状态使用 `TypedDict`（对应 §7.2 的子集），图固定为三个节点：

```text
START -> prepare(加载快照 + 组装上下文) -> generate(模型调用) -> finalize(落库)
                                        \-> finalize(error)
```

- 图在进程内编译一次并复用；每次 Run 传入独立的 state。
- 不启用 checkpointer：A0 在 Worker 内同步执行、无断点恢复需求；`0016` 引入租约与 fencing 时再评估持久化。
- 节点内的数据库访问使用显式传入的连接池，图本身不持有连接。

### D4. 上下文预算与裁剪

预算常量取自 §7.3；token 用 `ceil(字符数 / 4)` 估算（无分词器依赖，误差在可接受范围），并在 Run 记录真实用量用于校准。

组装顺序：系统模板 → Agent 指令与 SOP → 历史 → 输出预留。历史取最近 10 轮（最多 20 条，按 `provider_created_at, external_id` 排序），超限从最早的消息开始丢弃，记录 `truncated_messages` 与 `context_truncated`。A0 没有工具与检索，裁剪顺序退化为"只裁历史"。

### D5. 不可信内容隔离

系统模板为版本化常量；客户消息进入 `<customer_messages>` 数据块，每条带 `[inbound|outbound]` 标注与时间。指令段只拼接 Agent 快照中的 `instructions`/`sop`，客户内容永远不出现在指令段。测试断言注入文本只出现在数据块内。

### D6. 模型客户端

`ModelClient` 协议：

```python
class ModelClient(Protocol):
    async def complete(self, request: ModelRequest) -> ModelResult: ...
```

- `AnthropicModelClient`：`POST {base_url}/v1/messages`，`x-api-key` + `anthropic-version`，超时取 `MODEL_TIMEOUT_SECONDS`（默认 60，与 §7.5 Run 超时一致）。
- 无 `MODEL_API_KEY` 时直接抛 `ModelUnavailable`，不发请求——本地与 CI 默认走降级路径。
- 错误统一映射为 `ModelUnavailable`，由 `generate` 节点写入 `MODEL_UNAVAILABLE` 并终止。
- `0010` 会把该协议抽成网关，增加供应商适配与计费；本变更只保证接口稳定。

### D7. 幂等与执行

`AgentRunHandler` 处理 `agent.run.requested`：

1. `INSERT ... ON CONFLICT (input_message_id, agent_version_id) DO NOTHING`；冲突即"已执行过"，事件直接完成。
2. 读取版本快照与历史，调用编译好的图。
3. 终态写回（`succeeded`/`failed`），保存草稿或错误码。

Run 在 Worker 内同步执行：一次模型调用最长 60s，Worker 单并发，事件在调用期间保持 `processing`；崩溃由 outbox 租约回收后重试，唯一约束保证不会重复执行。

### D8. 查询 API 与权限

`GET /agent-runs/{id}` 返回状态、版本、草稿、错误码与耗时；权限点 `run:read`，`tenant_admin` 与 `agent` 角色都授予，平台角色同样。跨租户通过 RLS + 显式判断返回 404。

### D9. 与 ADR-005 / ADR-011 的边界

- 遵循 ADR-005：进程内模块、outbox 触发、只写 `agent.agent_runs`。
- 不引入 ADR-011 的 fencing/租约：A0 无发送、无竞争写入；`state` 只做单向迁移。
- 拆分独立服务的条件写在 ADR-005，本变更不预留双路径。

## Risks / Trade-offs

- [同步执行阻塞 Worker] → 单并发 + 60s 超时；压测出现积压时按 ADR-005 拆分。
- [token 估算偏差] → 保守预算 + 记录真实用量；`0010` 引入真实分词统计后校准。
- [LangGraph 增加依赖与升级成本] → 图保持三节点、状态可序列化，升级风险局限于一个模块。
- [测试误打真实模型] → 全部测试使用 `FakeModelClient`；真实调用只出现在手动验证。
- [未持久化完整 prompt] → 避免复制客户隐私；排障依赖草稿、裁剪标记与 trace 字段。

## Migration Plan

1. `0010-agent-runs.sql`：建表、唯一约束、RLS、`saas_app` 授权。
2. `0011-run-permissions.sql`：插入 `run:read` 并回填存量角色。
3. 部署顺序：迁移 → `saas-api`（查询 API 与触发字段）→ `saas-worker`（执行图）。Worker 未就绪时事件排队，不丢数据。
4. 配置：`MODEL_PROVIDER`、`MODEL_BASE_URL`、`MODEL_API_KEY`、`MODEL_NAME`、`MODEL_TIMEOUT_SECONDS`；无凭据时 Run 按降级路径失败。
5. 回滚：先停 Worker，再回滚 API，最后按 down migration 删表；已产生的 Run 仅限未投产环境丢弃。

## Open Questions

- 默认模型与供应商在 `0010` 确定；本变更默认取通用 Anthropic Messages 接口，允许通过 `MODEL_BASE_URL` 指向兼容网关。
- 是否需要在 `output_draft` 之外保存结构化输出（引用、置信度）：等 `0009` 引入检索后一起定义。
