# Design

## Context

见 `proposal.md`。影响实现的现状：

- `0007` 的 `agent_runtime/model.py` 直接实现 Anthropic Messages；`0008`/`0009` 各自构建 embedding 客户端（OpenAI 兼容 + 本地 hash）。
- `analytics` schema 尚不存在；`§3.3` 已将 `usage_ledger` 定义为追加写。
- 模型调用在 Worker 进程内执行，失败按 §7.6 降级。

## Goals / Non-Goals

**Goals:**

- 业务模块只依赖网关接口，切换供应商不改业务代码。
- 每次成功调用都有可追溯的用量与成本记录。
- 重试行为确定：只重试瞬时错误，且有上限。

**Non-Goals:**

- 不做模型路由、自动降级、配额与对账。

## Decisions

### D1. 模块结构

`modules/model_gateway/`：

- `gateway.py`：`ModelGateway`，对外提供 `chat()` 与 `embed()`，负责重试、错误分类与记账。
- `providers.py`：`AnthropicChatProvider`、`OpenAICompatibleChatProvider`、`OpenAICompatibleEmbeddingProvider`、`HashEmbeddingProvider`。
- `usage.py`：用量记录器（best-effort 写入 `analytics.usage_ledger`）。
- `pricing.py`：从 `MODEL_PRICING_JSON` 解析模型单价。

### D2. 配置

| 配置 | 说明 |
|---|---|
| `MODEL_PROVIDER` | `anthropic`（默认）或 `openai` |
| `MODEL_BASE_URL` / `MODEL_API_KEY` / `MODEL_NAME` / `MODEL_TIMEOUT_SECONDS` | chat 供应商参数 |
| `MODEL_MAX_RETRIES` | 默认 2 |
| `MODEL_PRICING_JSON` | `{"<model>": {"input_per_1m": 3, "output_per_1m": 15, "embedding_per_1m": 0.1}}` |
| `EMBEDDING_PROVIDER` | `openai`（默认，若配置了 base URL）或 `hash` |
| `EMBEDDING_BASE_URL` / `MODEL` / `API_KEY` / `DIMENSIONS` / `TIMEOUT_SECONDS` | embedding 参数 |

`EMBEDDING_PROVIDER` 未显式配置时：有 `EMBEDDING_BASE_URL` 用 OpenAI 兼容，否则用 hash（保持本地可跑）。

### D3. 统一接口

```python
@dataclass(frozen=True)
class UsageContext:
    tenant_id: str
    workspace_id: str
    agent_run_id: str | None = None

class ModelGateway:
    async def chat(self, request: ChatRequest, usage: UsageContext) -> ChatResult: ...
    async def embed(self, texts: list[str], usage: UsageContext) -> list[list[float]]: ...
```

`ChatResult` 含文本、模型、输入/输出 token；`ChatRequest` 含 system、prompt、model、温度与 max tokens。

### D4. 重试与错误

- 瞬时：超时、429、5xx → 重试，退避 `0.5 * 2^n` 秒，最多 `MODEL_MAX_RETRIES` 次。
- 永久：其他 4xx、无凭据、返回结构不符 → 不重试。
- 统一抛 `ModelUnavailable(permanent: bool)`；运行时据此决定 Run 失败（A0 无重试语义）。
- Embedding 批量调用同样适用。

### D5. 用量记账

`0016-usage-ledger.sql`：

```text
analytics.usage_ledger
  id, tenant_id, workspace_id, agent_run_id, provider, model,
  usage_type (chat_input/chat_output/embedding), quantity bigint,
  unit_cost numeric(18,8), amount numeric(18,6), currency,
  occurred_at, created_at
```

- 追加写触发器（UPDATE/DELETE 拒绝），RLS 按租户。
- 每次成功调用写 1–3 行：chat 输入、chat 输出（有 usage 时）、embedding。
- 单价按模型从配置取；未配置时 `unit_cost=0`、`amount=0`，仍保留数量。
- 写入失败只记 warn，不影响模型结果（与审计一致）。

### D6. 集成

- `AgentRunService` 改为依赖 `ModelGateway`；chat 调用带 `UsageContext(..., agent_run_id=run_id)`，Run 仍保存 token 用量。
- `KnowledgeService` 与 `RetrievalService` 的 embedding 改经网关，带租户/工作空间；摄取没有 run，检索也没有。
- 现有 `AnthropicModelClient` 的 HTTP 细节移入 `AnthropicChatProvider`，业务代码不再直接构造供应商客户端。

### D7. 阈值校准脚本

`scripts/calibrate_threshold.py`：给定知识库版本与若干查询，采样 top-1 相似度并输出 P10/P50/P90；用于在真实 bge-m3 上校准 0.35 默认阈值，不修改代码常量。

## Risks / Trade-offs

- [每次调用多一次插入] → 用量写入 best-effort，失败不阻断；`0020` 可再做异步聚合。
- [重试可能重复计费] → 只对失败请求重试，成功响应不重放；对 429/5xx 的重复计费由供应商侧承担，金额记录以实际响应为准。
- [供应商响应结构差异] → 适配器统一转换，测试覆盖两种结构。
- [单价配置错误导致成本失真] → 记录模型与数量，`0020` 可重算；单价变更不改历史行。

## Migration Plan

1. `0016-usage-ledger.sql`：建 `analytics` schema、表、追加写触发器、RLS、授权。
2. 配置：新增 `MODEL_PROVIDER`、`MODEL_MAX_RETRIES`、`EMBEDDING_PROVIDER`、`MODEL_PRICING_JSON`；compose 透传。
3. 部署：迁移 → `saas-api` → `saas-worker`；旧配置仍可运行（默认 Anthropic + hash embedding）。
4. 回滚：删表与 schema；业务代码回滚到直接客户端版本。

## Open Questions

- 是否需要对 embedding 的批量大小与重试做供应商差异化配置：等真实端点接入后再定。
- 成本币种目前固定 USD；多币种留到 `0020`。
