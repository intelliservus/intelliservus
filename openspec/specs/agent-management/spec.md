# agent-management Specification

## Purpose

定义 Agent 配置如何以草稿演进、如何冻结为不可变版本、以及如何在版本之间发布与回滚。本能力只管理配置与版本指针，不执行推理，也不决定自治行为。

## Requirements

### Requirement: Agent 草稿创建与读取

系统 SHALL 允许在工作空间内创建 Agent，并保存一份可编辑的草稿配置。同一 Workspace 内 Agent 名称 MUST 唯一。

#### Scenario: 创建 Agent

- **WHEN** 租户管理员在某 Workspace 创建 Agent 并提供名称
- **THEN** 返回 201 与 Agent 标识
- **AND** 草稿配置以默认值初始化

#### Scenario: 名称重复

- **WHEN** 同一 Workspace 内创建同名 Agent
- **THEN** 返回 409 `RESOURCE_CONFLICT`

#### Scenario: 读取 Agent

- **WHEN** 调用者读取本租户范围内的 Agent
- **THEN** 返回草稿配置、当前生效版本与状态

### Requirement: 草稿更新

系统 SHALL 允许更新草稿配置，且更新 MUST 只影响草稿，不得改变任何已创建的版本。

#### Scenario: 更新草稿字段

- **WHEN** 调用者修改指令、SOP、模型参数、自治等级或接管策略
- **THEN** 草稿保存新值
- **AND** 已有版本的快照与 `checksum` 保持不变

#### Scenario: 非法配置

- **WHEN** 提交的自治等级不在 `A0`/`A1`/`A2` 之内，或必填字段为空
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 草稿保持原值

### Requirement: 版本创建与不可变性

系统 SHALL 在创建版本时把当前草稿冻结为不可变快照，记录版本号与 `checksum`。版本一旦创建 MUST NOT 被修改或删除。

#### Scenario: 创建版本

- **WHEN** 调用者为 Agent 创建版本
- **THEN** 生成递增的 `version_no` 与规范化快照
- **AND** 响应包含该版本的 `checksum`

#### Scenario: 尝试修改历史版本

- **WHEN** 任何路径尝试更新或删除已创建的版本
- **THEN** 数据库拒绝该操作
- **AND** 原快照与 `checksum` 保持不变

#### Scenario: 快照完整性

- **WHEN** 读取版本快照并重算 `checksum`
- **THEN** 结果与存储值一致
- **AND** 快照包含 `schema_version` 与全部已支持配置项

### Requirement: 发布

系统 SHALL 允许把某个已存在的版本设为 Agent 的生效版本，并记录审计。发布 MUST NOT 修改历史版本。

#### Scenario: 发布指定版本

- **WHEN** 调用者发布属于该 Agent 的版本
- **THEN** `active_version_id` 指向该版本
- **AND** 写入审计记录

#### Scenario: 发布其他 Agent 的版本

- **WHEN** 版本不属于该 Agent
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 生效版本保持不变

### Requirement: 回滚

系统 SHALL 允许把生效版本指回历史版本，历史 Run 引用的版本不受影响。

#### Scenario: 回滚到历史版本

- **WHEN** 调用者回滚到某个历史版本
- **THEN** `active_version_id` 指向该历史版本
- **AND** 写入审计记录

#### Scenario: 回滚后新会话使用目标版本

- **WHEN** 回滚完成后读取 Agent
- **THEN** 当前生效版本为回滚目标
- **AND** 版本历史与各版本快照保持原样

### Requirement: 版本历史

系统 SHALL 提供 Agent 的版本列表，按版本号排序并包含 `checksum`、创建时间与创建者。

#### Scenario: 列出版本

- **WHEN** 调用者查询某 Agent 的版本历史
- **THEN** 返回该 Agent 的全部版本
- **AND** 标出当前生效版本

### Requirement: 授权与隔离

Agent 端点 MUST 校验 `agent:read` 或 `agent:manage`。跨租户访问 MUST 拒绝；已归档的 Agent MUST NOT 创建新版本或发布。

#### Scenario: 缺少权限

- **WHEN** 调用者没有对应权限点
- **THEN** 返回 403 `AUTH_FORBIDDEN`
- **AND** 写入 `decision = deny` 的审计记录

#### Scenario: 跨租户访问

- **WHEN** 租户用户访问其他租户的 Agent
- **THEN** 返回 404 或 403
- **AND** 响应不泄露该资源是否存在

#### Scenario: 已归档 Agent

- **WHEN** 对 `status = archived` 的 Agent 创建版本或发布
- **THEN** 返回 409 `RESOURCE_CONFLICT`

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
