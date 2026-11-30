# tool-execution Specification

## ADDED Requirements

### Requirement: 工具版本历史查询

系统 SHALL 提供 `GET /tools/{id}/versions`，返回工具的全部不可变版本，按 `version_no` 升序。权限 MUST 校验 `tool:read`，跨租户/跨工作空间 MUST 不可见。

#### Scenario: 版本列表

- **WHEN** 有权限用户请求工具版本
- **THEN** 返回版本号、方法、地址模板、风险等级与 checksum

#### Scenario: 工具不存在

- **WHEN** 工具不存在或不在权限范围
- **THEN** 返回 404

### Requirement: 工具执行记录查询

系统 SHALL 提供 `GET /tools/{id}/executions`，按创建时间倒序返回该工具的执行记录。分页 MUST 使用 cursor + limit；SHALL 支持 `state` 过滤。权限 MUST 校验 `tool:read`。

#### Scenario: 执行记录列表

- **WHEN** 有权限用户请求执行记录
- **THEN** 返回状态、幂等键、耗时、拒绝码与脱敏摘要
- **AND** 不返回凭证或完整输入输出

#### Scenario: 按状态过滤

- **WHEN** 请求携带 `state`
- **THEN** 只返回该状态的执行记录

#### Scenario: 翻页

- **WHEN** 请求携带 cursor
- **THEN** 返回下一页且不重复
