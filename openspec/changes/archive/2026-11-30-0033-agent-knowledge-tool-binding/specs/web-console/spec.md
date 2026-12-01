# web-console Specification

## ADDED Requirements

### Requirement: Agent 知识库与工具绑定

Agent 详情页 SHALL 展示并允许有权限用户编辑草稿的知识库版本与工具版本绑定。知识库 MUST 来自当前工作空间，且只能选择已发布版本；工具 MUST 来自当前工作空间，并按工具版本选择。保存 MUST 调用既有 `PATCH /agents/{id}`。

#### Scenario: 查看当前绑定

- **WHEN** 用户打开 Agent 详情
- **THEN** 显示当前知识库版本与已绑定工具版本

#### Scenario: 选择知识库版本

- **WHEN** 用户选择知识库及其已发布版本并保存
- **THEN** 草稿保存 `knowledge_base_version_id`
- **AND** 页面显示新绑定

#### Scenario: 选择工具版本

- **WHEN** 用户勾选一个或多个工具版本并保存
- **THEN** 草稿保存 `tool_version_ids`
- **AND** 页面显示已选工具版本

#### Scenario: 清空绑定

- **WHEN** 用户清空知识库或工具选择并保存
- **THEN** 绑定被移除

#### Scenario: 无权限

- **WHEN** 用户缺少 `agent:manage`
- **THEN** 绑定只读展示
- **AND** 不显示保存入口

### Requirement: 绑定错误处理

系统 SHALL 在知识库/工具列表加载失败时显示可重试错误；保存被后端拒绝时 MUST 显示错误并保留选择。

#### Scenario: 列表加载失败

- **WHEN** 知识库、版本或工具列表加载失败
- **THEN** 显示可重试错误

#### Scenario: 保存被拒绝

- **WHEN** 后端拒绝跨工作空间或未发布版本
- **THEN** 页面显示服务端错误
- **AND** 保留用户选择
