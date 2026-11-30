# web-console Specification

## ADDED Requirements

### Requirement: 审计日志查询页面

系统 SHALL 提供审计日志页面，支持按 action、decision、resourceType、actorId 与时间范围过滤。查询 MUST 使用 `audit:read` 权限；租户用户 MUST 只能看到本租户记录。

#### Scenario: 过滤查询

- **WHEN** 用户提交一个或多个过滤条件
- **THEN** 只显示满足条件的审计记录

#### Scenario: 清空过滤

- **WHEN** 用户清空过滤条件
- **THEN** 恢复显示全部可见记录

#### Scenario: 租户隔离

- **WHEN** 租户用户查询审计日志
- **THEN** 只显示本租户记录
- **AND** 不泄露其他租户记录

### Requirement: 审计 cursor 分页

审计页面 MUST 使用 cursor + limit 分页，MUST NOT 使用 offset 或前端切片。上一页/下一页 MUST 使用对应游标；过滤条件变化 MUST 重置游标。

#### Scenario: 下一页

- **WHEN** 用户点击下一页
- **THEN** 使用返回的 `next_cursor` 请求下一页
- **AND** 不重复显示上一页记录

#### Scenario: 过滤后重置

- **WHEN** 用户修改过滤条件并提交
- **THEN** 从第一页开始查询

#### Scenario: 无更多记录

- **WHEN** 没有 `next_cursor`
- **THEN** 下一页不可用

### Requirement: 审计详情

列表 SHALL 展示时间、操作者、动作、资源、决定与详情摘要；用户 MUST 能展开查看单条记录的 details JSON。

#### Scenario: 展开详情

- **WHEN** 用户展开一条审计记录
- **THEN** 显示该记录的 details 内容

#### Scenario: 空列表

- **WHEN** 查询结果为空
- **THEN** 显示空态

### Requirement: 审计错误与权限

页面 SHALL 在请求失败时显示可重试错误；缺少 `audit:read` MUST NOT 渲染业务内容；后端 403 MUST 显示为错误。

#### Scenario: 加载失败

- **WHEN** 审计查询失败
- **THEN** 显示可重试错误

#### Scenario: 无权限

- **WHEN** 当前主体缺少 `audit:read`
- **THEN** 不渲染审计内容
- **AND** 不发起越权请求
