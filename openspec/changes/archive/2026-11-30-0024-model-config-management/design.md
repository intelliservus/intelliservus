# Design: 模型配置管理

## Context

`model_gateway` 从 `Settings` 读取单一供应商配置（`MODEL_PROVIDER`、`MODEL_BASE_URL`、`MODEL_API_KEY`、`MODEL_NAME`），AgentVersion 快照只保存 `model.name` 与采样参数。事实源 §12.3 仍要求供应商与模型配置的管理端点。控制台已注册 `/models` 模块与 `model:read` 权限，但后端没有对应能力。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 配置归属 | 平台级 / 租户级 | **平台级** | §12.3 端点无 workspace/tenant 前缀；模型供应商是平台资源 |
| 凭证存储 | 明文 / 环境变量引用 / 信封加密 | **信封加密到 `model.providers`** | 与工具凭证、Chatwoot secret 一致；API 只返回掩码 |
| 访问控制 | 任一登录用户 / 平台管理员 | **`model:read` / `model:manage`，仅平台管理员** | 避免租户管理员修改全局供应商 |
| 供应商类型 | 任意字符串 / 枚举 | **`anthropic` / `openai`** | 与现有 `ModelGateway` 支持的两种适配器一致 |
| 运行时接入 | 本变更接入 / 后续 | **后续** | 动态 provider 注入需要改造网关构造与出站配置，属独立垂直切片 |
| 列表分页 | 全量 / cursor | **全量（有界）** | 供应商与配置数量小；避免为小集合引入分页 |

## Data Model

```sql
model.providers(
  id uuid pk, name text unique, kind text check (anthropic/openai),
  base_url text, api_key_ciphertext bytea, api_key_mask text,
  status text check (active/disabled), created_by uuid,
  created_at, updated_at
)

model.configs(
  id uuid pk, name text unique, provider_id uuid fk,
  model_name text, temperature numeric(3,2), max_tokens integer,
  status text check (active/disabled), created_by uuid,
  created_at, updated_at
)
```

## Interfaces

- `GET /model-providers` → `[{id, name, kind, baseUrl, apiKeyMask, status, createdAt}]`
- `POST /model-providers` `{name, kind, baseUrl, apiKey}` → 201 + 上述掩码视图
- `GET /model-configs` → `[{id, name, providerId, modelName, temperature, maxTokens, status, createdAt}]`
- `POST /model-configs` `{name, providerId, modelName, temperature?, maxTokens?}` → 201

## Failure Modes

- `SECRET_ENCRYPTION_KEY` 缺失：返回 503 `SYS_DEPENDENCY_UNAVAILABLE`。
- 名称重复：409 `RESOURCE_CONFLICT`。
- 供应商不存在或停用：400 `PARAM_INVALID`。
- base URL 非 http/https 或含 userinfo：400 `PARAM_INVALID`。
- 非平台管理员：403 `AUTH_FORBIDDEN`。

## Security Considerations

- API key 只在创建请求中出现，落库为 AES-GCM 密文；响应只含掩码。
- 不记录明文凭证到日志或审计。
- 所有写操作写 `audit_logs`。

## Alternatives Considered

- 复用 `integration.secrets`：可行，但供应商凭证与供应商生命周期绑定，单表列更简单，且避免跨模块读密钥表。
- 把配置做成租户级：与 §12.3 端点形态和控制台导航不符。

## Rollout / Rollback

- 新增 schema 与端点，不改运行时行为；回滚删除路由与迁移即可。
- 迁移只新增表，不影响既有数据。
