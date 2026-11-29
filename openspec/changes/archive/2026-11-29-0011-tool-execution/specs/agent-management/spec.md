# Spec Delta

## ADDED Requirements

### Requirement: 版本快照的工具版本绑定

系统 MUST 在创建 Agent 版本时校验快照中的 `tool_version_ids`：每个标识必须指向同一 Workspace 内已启用的工具的有效版本；任一校验失败 MUST 拒绝创建版本。绑定 MUST 记录工具版本的风险等级与作用域，供执行链使用。

#### Scenario: 绑定有效工具版本

- **WHEN** 草稿引用了本 Workspace 内已启用工具的版本
- **THEN** 版本创建成功
- **AND** 快照保存 `tool_version_ids`

#### Scenario: 引用不存在或已停用

- **WHEN** 引用的工具版本不存在或对应工具已停用
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不创建版本

#### Scenario: 跨租户引用

- **WHEN** 引用的工具版本属于其他租户或工作空间
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不泄露该版本是否存在

#### Scenario: 风险记录

- **WHEN** 工具版本的风险等级为 R2
- **THEN** 绑定记录该风险等级
- **AND** 执行链按该等级与自治模式判定

#### Scenario: 未绑定工具

- **WHEN** 草稿的 `tool_version_ids` 为空
- **THEN** 允许创建版本
- **AND** 运行时不可调用任何工具
