# model-gateway Specification

## ADDED Requirements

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
