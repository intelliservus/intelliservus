# agent-runtime Specification

## ADDED Requirements

### Requirement: 工作空间待确认草稿列表

系统 SHALL 提供按工作空间查询草稿的只读接口，支持 `state` 过滤、`limit` 与 cursor 分页，按创建时间倒序返回。查询 MUST 校验 `run:read` 与工作空间范围；跨租户或越权访问 MUST 返回未找到或拒绝，且不得泄露其他租户数据。

#### Scenario: 查询待确认草稿

- **WHEN** 有权限用户请求本工作空间的 `state=pending` 草稿
- **THEN** 返回草稿文本、会话、Run、来源自治级别、状态与时间
- **AND** 只包含本工作空间数据

#### Scenario: 分页

- **WHEN** 结果超过 limit
- **THEN** 返回 `next_cursor`
- **AND** 使用该 cursor 能继续读取下一页且不重复

#### Scenario: 跨租户访问

- **WHEN** 用户请求其他租户或无权访问的工作空间
- **THEN** 返回未找到或拒绝
- **AND** 不返回任何草稿内容

#### Scenario: 空结果

- **WHEN** 工作空间没有符合条件的草稿
- **THEN** 返回空列表与空的 `next_cursor`
