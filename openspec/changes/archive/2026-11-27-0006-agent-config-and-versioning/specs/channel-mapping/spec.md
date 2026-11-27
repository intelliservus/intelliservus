# Spec Delta

## ADDED Requirements

### Requirement: 渠道绑定默认 Agent

系统 SHALL 允许渠道绑定本 Workspace 中已发布版本的 Agent。绑定 MUST 拒绝其他租户、未发布版本或已归档的 Agent。

#### Scenario: 绑定成功

- **WHEN** 调用者为渠道指定本 Workspace 中已发布的 Agent
- **THEN** 渠道记录保存 `default_agent_id`
- **AND** 后续读取渠道时返回该绑定

#### Scenario: Agent 尚未发布

- **WHEN** 指定的 Agent 没有生效版本
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 渠道绑定保持不变

#### Scenario: 跨租户 Agent

- **WHEN** 指定的 Agent 不属于渠道所在 Workspace 的租户
- **THEN** 返回 404 或 403
- **AND** 不泄露该 Agent 是否存在

#### Scenario: 已归档 Agent

- **WHEN** 指定的 Agent 已归档
- **THEN** 返回 409 `RESOURCE_CONFLICT`
- **AND** 渠道绑定保持不变
