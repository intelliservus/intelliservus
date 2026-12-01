# agent-management Specification

## ADDED Requirements

### Requirement: Agent 草稿绑定契约

系统 SHALL 在 `PATCH /agents/{id}` 请求中接受可选 `knowledge_base_version_id` 与 `tool_version_ids`，并将其合并进 Agent 草稿快照。绑定 MUST 属于当前工作空间；知识库版本 MUST 已发布，工具版本 MUST 存在且可用。

#### Scenario: 保存绑定

- **WHEN** 请求携带有效的知识库版本与工具版本
- **THEN** 草稿快照更新
- **AND** 后续创建版本时包含这些绑定

#### Scenario: 跨工作空间

- **WHEN** 绑定的知识库版本或工具版本属于其他工作空间
- **THEN** 返回 400 `PARAM_INVALID`

#### Scenario: 清空绑定

- **WHEN** 请求显式传入 `null` 或空数组
- **THEN** 对应绑定被清空
