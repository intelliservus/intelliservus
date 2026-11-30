# agent-runtime Specification

## ADDED Requirements

### Requirement: Run 列表查询

系统 SHALL 提供 `GET /workspaces/{id}/agent-runs`，按创建时间倒序返回工作空间的 Run。分页 MUST 使用 cursor + limit；SHALL 支持 `conversation_id` 与 `state` 过滤。权限 MUST 校验 `run:read`，跨租户/跨工作空间 MUST 不可见。

#### Scenario: 默认列表

- **WHEN** 有权限用户请求工作空间 Run 列表
- **THEN** 返回按创建时间倒序的 Run 摘要
- **AND** 提供 `next_cursor`（如有更多）

#### Scenario: 过滤

- **WHEN** 请求携带 `conversation_id` 或 `state`
- **THEN** 只返回满足条件的 Run

#### Scenario: 翻页

- **WHEN** 请求携带上一页返回的 cursor
- **THEN** 返回下一页且不重复上一页记录

#### Scenario: 隔离

- **WHEN** 用户请求其他租户或工作空间的 Run
- **THEN** 返回空列表或 404
- **AND** 不泄露资源存在性
