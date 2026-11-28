# Proposal

## Why

`0004`/`0005` 之后，经签名校验、映射解析和业务幂等的入站消息已经落在 `support.messages` 与 `message_processing_records`，但没有任何运行时去消费它们：`agent.agent_runs` 表不存在，M2 的「A0 影子模式产生建议但不发送」无法演示，AC-OBS-01 要求的「Webhook → Run → 模型 → 检索 → 工具 → 发送」链路也缺失 Run 段。

ADR-005 已定：A0 阶段 Runtime 作为 `saas-worker` 进程内模块、由 outbox 事件触发，内部 HTTP 端点只保留契约；本变更按该结论落地第一段运行时。

## What Changes

- 建立 `agent.agent_runs`：状态机（`queued`/`running`/`succeeded`/`failed`/`cancelled`/`superseded`）、`output_draft`、模型与 token 用量、`trace_id`，`(input_message_id, agent_version_id)` 唯一保证同一消息不重复执行。
- 触发链路：Adapter 发布入站消息后，如果渠道绑定了默认 Agent，入队 `agent.run.requested`；没有绑定则不产生 Run。
- Runtime 模块（LangGraph `StateGraph`）：加载渠道默认 Agent 的**已发布版本快照** → 按 §7.3 预算组装上下文 → 调用模型 → 把建议写入 `agent_runs.output_draft`，**不发送任何消息**。
- 不可信内容隔离：客户消息与历史按 §7.7 包裹为数据块，系统指令与客户内容在结构上分离。
- 降级：模型不可用或超时时 Run 置 `failed` 并记录 `MODEL_UNAVAILABLE`，不编造内容；模型凭据缺失时同样走该路径。
- 幂等：同一 `(input_message_id, agent_version_id)` 只执行一次；重复投递的 outbox 事件直接完成。
- 只读接口：`GET /agent-runs/{id}` 返回 Run 状态、版本、草稿与耗时，权限点 `run:read`。
- 最小 A0 回归夹具：用确定性假模型覆盖"有 Agent/无 Agent/无已发布版本/模型失败/超长历史/注入文本"等链路行为，作为 M2 的最小回归基线。
- 扩展 `packages/api-contracts/openapi.yaml` 并生成类型。

## Capabilities

### New Capabilities

- `agent-runtime`：A0 影子模式的 Run 生命周期、上下文组装与预算、模型调用与降级、不可信内容隔离、Run 可追溯。

### Modified Capabilities

- `support-adapter`：已发布入站消息在渠道绑定默认 Agent 时触发 `agent.run.requested`；未绑定时行为不变。

## Impact

- **代码**：`apps/saas-api` 新增 `modules/agent_runtime/`（图、上下文、模型客户端、Run 服务、路由）；`support_adapter` 增加触发点；`channel_mapping` 的解析结果带上 `default_agent_id`。
- **接口**：新增 `GET /agent-runs/{id}`；不新增公开端点。
- **数据**：新增 `agent.agent_runs`；不修改 `support.conversations`（`ai_status` / `handoff_status` 留到真正发送与接管的变更）。
- **依赖**：新增 `langgraph` 运行时依赖。
- **配置**：新增 `MODEL_PROVIDER`、`MODEL_BASE_URL`、`MODEL_API_KEY`、`MODEL_NAME`、`MODEL_TIMEOUT_SECONDS`。
- **文档**：事实源 §19 M2、附录 B、§12.3、§20.9；ADR-005 已在本次规划中关闭。
- **前置依赖**：`0004`（outbox Worker、事件）、`0005`（映射、`channels.default_agent_id`）、`0006`（不可变版本快照）、ADR-005（已定）。
- **后续依赖**：`0010` 抽取模型网关；`0014`/`0015` 接管会话状态与发送；`0016` 引入 fencing 与并发加固；`0017` 承接正式评测集。

## Out of Scope

- **不发送任何回复**：A0 只写影子建议；A1/A2、草稿确认与 Chatwoot 发送属于 `0014`。
- **不做会话状态机**：`ai_status` / `handoff_status` / 握手迁移留给 `0014`/`0015`；本变更不改变 `support.conversations`。
- **不做工具调用、知识检索、RAG**：分别属于 `0011`、`0008`/`0009`。
- **不做并发租约与 fencing**：§4.2 的领取/续租/`fencing_token` 依赖 ADR-011（仍待定），A0 在 Worker 内同步执行，不引入领取竞争。
- **不做正式评测平台**：只交付确定性的最小回归夹具；评分与门禁属于 `0017`。
- **不接 Langfuse / OpenTelemetry 后端**：Run 内持久化 trace 字段与结构化日志，后端接入属于 `0022`。
- **不拆独立 Runtime 服务**：ADR-005 的拆分条件未触发。
