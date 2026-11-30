# model-gateway Specification

## Purpose

定义平台访问模型供应商的统一入口：chat 与 embedding 调用、供应商适配、超时重试、错误分类，以及每次调用的用量与成本记账。本能力不做模型路由、不决定业务授权。

## Requirements

### Requirement: 统一调用入口

系统 MUST 通过网关发起所有 chat 与 embedding 调用，业务模块 MUST NOT 直接调用供应商 HTTP 接口。

#### Scenario: chat 调用

- **WHEN** 运行时需要模型生成
- **THEN** 通过网关发起请求
- **AND** 网关返回统一的结果结构

#### Scenario: embedding 调用

- **WHEN** 摄取或检索需要向量
- **THEN** 通过网关发起批量 embedding
- **AND** 返回的维度与配置一致

### Requirement: 供应商适配

系统 SHALL 支持 Anthropic Messages 与 OpenAI 兼容接口，并通过配置选择；切换供应商 MUST NOT 要求修改业务代码。

#### Scenario: Anthropic

- **WHEN** 配置为 Anthropic
- **THEN** 网关使用 Messages 接口与对应鉴权头

#### Scenario: OpenAI 兼容

- **WHEN** 配置为 OpenAI 兼容
- **THEN** 网关使用 `/v1/chat/completions` 与 `/v1/embeddings`
- **AND** 允许通过 base URL 指向兼容网关

### Requirement: 超时与重试

系统 SHALL 对超时、429 与 5xx 做有界重试（默认 2 次，指数退避）；其他 4xx MUST 直接失败。所有失败 MUST 映射为统一的模型不可用错误。

#### Scenario: 瞬时错误重试

- **WHEN** 供应商返回 429 或 5xx
- **THEN** 网关按退避重试
- **AND** 重试次数不超过配置上限

#### Scenario: 永久错误

- **WHEN** 供应商返回 400 或 401
- **THEN** 不重试，直接失败
- **AND** 错误被归类为永久失败

#### Scenario: 未配置凭据

- **WHEN** 没有可用的 API Key
- **THEN** 不发起网络请求
- **AND** 返回模型不可用错误

### Requirement: 用量与成本记账

系统 SHALL 在每次成功调用后写入一条追加的用量记录，包含租户、工作空间、可选 Run、供应商、模型、用量类型、数量、单价、金额与时间。

#### Scenario: chat 用量

- **WHEN** 一次 chat 调用成功
- **THEN** 分别记录输入与输出 token 的用量与成本

#### Scenario: embedding 用量

- **WHEN** 一次 embedding 调用成功
- **THEN** 记录 token 用量与成本

#### Scenario: 无单价配置

- **WHEN** 模型没有配置单价
- **THEN** 用量仍然记录
- **AND** 金额记为零并保留可追溯信息

#### Scenario: 追加写

- **WHEN** 任何路径尝试修改或删除用量记录
- **THEN** 数据库拒绝该操作

### Requirement: 模型供应商与配置管理

系统 SHALL 提供平台级模型供应商与模型配置的管理端点：`GET/POST /model-providers` 与 `GET/POST /model-configs`。端点 MUST 校验 `model:read` / `model:manage`，仅平台管理员可访问。供应商凭证 MUST 信封加密存储，任何 API MUST NOT 回传明文，只返回掩码。模型配置 MUST 引用存在且启用的供应商。

#### Scenario: 创建供应商

- **WHEN** 平台管理员提交名称、类型、base URL 与 API key
- **THEN** 返回 201 与掩码视图
- **AND** 响应不含明文密钥

#### Scenario: 名称重复

- **WHEN** 使用已存在的供应商名称创建
- **THEN** 返回 409 `RESOURCE_CONFLICT`

#### Scenario: 非法 base URL

- **WHEN** base URL 不是 http/https 或包含 userinfo
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不创建供应商

#### Scenario: 创建模型配置

- **WHEN** 平台管理员引用启用中的供应商创建配置
- **THEN** 返回 201 与配置详情

#### Scenario: 供应商不存在或停用

- **WHEN** 模型配置引用不存在或停用的供应商
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不创建配置

#### Scenario: 非平台管理员

- **WHEN** 租户用户访问模型配置端点
- **THEN** 返回 403 `AUTH_FORBIDDEN`
- **AND** 写入拒绝审计
