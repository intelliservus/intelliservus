# Spec Delta

## ADDED Requirements

### Requirement: 版本快照的知识库绑定

系统 MUST 在创建 Agent 版本时校验快照中的 `knowledge_base_version_id`：该版本必须存在、属于同一 Workspace 且已发布；校验失败 MUST 拒绝创建版本。

#### Scenario: 绑定有效版本

- **WHEN** 草稿引用了本 Workspace 已发布的知识库版本
- **THEN** 版本创建成功
- **AND** 快照保存该引用

#### Scenario: 引用不存在或未发布

- **WHEN** 引用的知识库版本不存在或尚未发布
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不创建版本

#### Scenario: 跨租户引用

- **WHEN** 引用的知识库版本属于其他租户或工作空间
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不泄露该版本是否存在

#### Scenario: 未绑定知识库

- **WHEN** 草稿的 `knowledge_base_version_id` 为空
- **THEN** 允许创建版本
- **AND** 运行时不做检索
