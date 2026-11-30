# Change: 模型配置管理

## Why

事实源 §12.3 管理 API 清单要求 `GET/POST /model-providers` 与 `GET/POST /model-configs`，但 `0010-model-gateway` 只实现了运行时模型调用与用量记账，proposal 明确「不新增公开端点」，这 4 个端点至今没有实现，也没有任何 change 承接。控制台 `/models` 模块因此只有占位页。

`0010` 已归档，无法回填；其他预编号 change 均不覆盖模型配置管理，故新建本变更。

## What Changes

- 新增 `model` schema：`model.providers`（供应商、base URL、信封加密凭证、掩码、状态）与 `model.configs`（名称、供应商、模型名、temperature、max_tokens、状态）。
- 新增 `GET/POST /model-providers`、`GET/POST /model-configs`，仅平台管理员可用，凭证只返回掩码。
- 新增 `model:read` / `model:manage` 权限点。
- 回写事实源 §12.3、附录 B 与 OpenAPI。

## Impact

- 受影响能力：`model-gateway`
- 受影响数据：新增 `model` schema 与迁移
- 受影响接口：4 个管理端点
- 前置依赖：`0010-model-gateway`
- 后续依赖：运行时按 AgentVersion 的模型配置选择供应商（本变更不接入）

## Out of Scope

- 运行时按 `model.configs` 动态选择供应商与凭证：当前运行时仍使用 `MODEL_*` 环境配置；动态解析需要改造 `ModelGateway` 的 provider 注入，单独立项。
- 模型配置的 PATCH/DELETE 与测试连通性：§12.3 只要求 GET/POST。
- 控制台模型配置页面：API-only 节奏。

## Acceptance

- 平台管理员可创建供应商并拿到掩码，响应不含明文密钥。
- 平台管理员可基于已有供应商创建模型配置；引用不存在或停用的供应商返回 `PARAM_INVALID`。
- 非平台管理员访问返回 403；未认证返回 401。
- OpenAPI 与 `schema.d.ts` 同步。
