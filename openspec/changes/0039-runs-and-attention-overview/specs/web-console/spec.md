# web-console Specification

## ADDED Requirements

### Requirement: Run 列表与筛选

系统 SHALL 在运行页默认展示当前工作空间的 Run 列表，支持按状态过滤与 cursor 分页。列表 MUST 展示状态、Agent、会话、开始时间、耗时与 token 用量，并允许进入 Run 详情；列表为空或失败 MUST 显示空态或可重试错误。

#### Scenario: 默认列表

- **WHEN** 用户打开运行页且已确定工作空间
- **THEN** 显示该工作空间的 Run 列表
- **AND** 不要求用户输入 Run ID

#### Scenario: 状态过滤与分页

- **WHEN** 用户选择状态或点击下一页
- **THEN** 只显示符合条件的 Run
- **AND** 使用 cursor 继续分页

#### Scenario: 进入详情

- **WHEN** 用户点击列表中的 Run
- **THEN** 打开该 Run 详情
- **AND** 返回列表时保留筛选与范围

## MODIFIED Requirements

### Requirement: Run 查询与详情

系统 SHALL 允许从列表进入 Run 详情，也保留按 Run ID 直接查询。详情 MUST 显示状态、Agent、会话、模型、token 用量、耗时、Trace ID 与错误码（如有）；查询不存在或跨租户 Run MUST 显示未找到。状态 MUST 使用用户可理解的中文标签。

#### Scenario: 查询成功

- **WHEN** 用户输入存在的 Run ID
- **THEN** 页面显示 Run 详情

#### Scenario: 未找到

- **WHEN** Run 不存在或不在权限范围
- **THEN** 页面显示未找到错误

#### Scenario: 从列表进入

- **WHEN** 用户从 Run 列表点击一行
- **THEN** 打开对应详情
- **AND** 可返回保留筛选条件的列表

### Requirement: 工作台概览

系统 SHALL 提供工作台页面，优先展示当前工作空间的待办与最近运行，实体数量作为次级信息。平台管理员 SHALL 可看到租户与工作空间数量；租户管理员 MUST 只看到本租户范围。

#### Scenario: 工作空间概览

- **WHEN** 用户选择工作空间
- **THEN** 优先显示待接管、待确认草稿、待审批工具、离线留言与失败 Run
- **AND** 同时显示渠道、Agent、知识库、工具数量

#### Scenario: 待办跳转

- **WHEN** 用户点击某个待办数量或条目
- **THEN** 跳转到待办中心或对应详情
- **AND** 保留当前工作空间范围

#### Scenario: 最近运行

- **WHEN** 工作空间有 Run
- **THEN** 显示最近若干 Run 的状态、时间与 Agent
- **AND** 可跳转 Run 详情

#### Scenario: 平台管理员

- **WHEN** 平台管理员打开工作台
- **THEN** 额外显示租户与工作空间数量

#### Scenario: 空数据

- **WHEN** 工作空间没有对应资源或待办
- **THEN** 卡片显示 0 或空态
