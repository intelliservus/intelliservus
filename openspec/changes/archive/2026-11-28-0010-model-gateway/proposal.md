# Proposal

## Why

`0007` 把模型调用写成了 `AnthropicModelClient` 的具体实现，`0008`/`0009` 各自构建 embedding 客户端；供应商适配、超时重试与 token 统计散落在三个模块里，`analytics.usage_ledger` 也还不存在。M2 的最后一项「模型网关」要求把供应商适配、超时重试与 Token 统计收拢为统一入口，并为 `0020` 的成本看板提供数据。

## What Changes

- 新增 `modules/model_gateway/`：统一的 chat 与 embedding 入口，按配置选择 Anthropic Messages 或 OpenAI 兼容接口，现有实现迁移为适配器。
- 超时与重试：对 429/5xx/超时做有界重试（默认 2 次，指数退避），4xx（除 429）直接失败；错误统一映射为 `ModelUnavailable`。
- 用量记账：新增 `analytics.usage_ledger`（追加写、RLS），每次成功调用写入 provider、model、usage_type、quantity、单价与金额；单价来自配置映射。
- 运行时与知识模块接入网关：Run 的 chat 调用携带 `agent_run_id`，摄取与检索的 embedding 调用携带租户/工作空间。
- 检索阈值校准脚本：采样真实 embedding 的相似度分布，输出建议阈值（默认仍为 0.35）。

## Capabilities

### New Capabilities

- `model-gateway`：供应商适配、统一调用入口、超时重试、用量与成本记账。

### Modified Capabilities

- `agent-runtime`：模型调用统一经网关，并在 Run 上记录用量归属。
- `knowledge`：向量化与查询向量统一经网关并记账。

## Impact

- **代码**：新增 `modules/model_gateway/`；`agent_runtime` 与 `knowledge` 改为依赖网关；新增校准脚本。
- **数据**：新增 `analytics` schema 与 `usage_ledger` 表。
- **配置**：`MODEL_PROVIDER`、`MODEL_MAX_RETRIES`、`EMBEDDING_PROVIDER`、`MODEL_PRICING_JSON` 等。
- **接口**：不新增公开端点；内部调用契约不变。
- **文档**：事实源 §2.2/§3.2/§19 M2、附录 B、§20.9；ADR-008 的阈值校准补充。
- **前置依赖**：`0007`（Runtime）、`0008`/`0009`（embedding 使用方）、ADR-008（已定）。
- **后续依赖**：`0020-analytics-and-cost` 读取 `usage_ledger` 做汇总与看板。

## Out of Scope

- **不做模型路由与多模型自动降级**：不按内容/成本自动切换模型，避免不可预测的成本与质量。
- **不做供应商计费对账与配额**：`usage_ledger` 只记录网关侧用量与配置单价，对账属于 `0020`。
- **不接 Langfuse**：观测后端属于 `0022`。
- **不做控制台的模型配置页面**：延续 API-only 节奏。
- **不做 embedding 供应商的多模型混用**：同一知识库仍要求同模型同维度。
