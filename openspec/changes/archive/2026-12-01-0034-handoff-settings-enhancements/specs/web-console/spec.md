# web-console Specification

## ADDED Requirements

### Requirement: 工作时间与节假日编辑

协作设置 SHALL 允许有权限用户编辑 7 天工作时间表与节假日列表。每周每天 SHALL 支持零个或多个 `HH:MM` 起止时间段；节假日 SHALL 为日期列表。保存 MUST 提交 `weekly_hours` 与 `holidays`。

#### Scenario: 添加时间段

- **WHEN** 用户为某天添加起止时间并保存
- **THEN** 设置保存该时间段

#### Scenario: 删除时间段

- **WHEN** 用户删除某天的时间段并保存
- **THEN** 设置不再包含该时间段

#### Scenario: 编辑节假日

- **WHEN** 用户添加或删除节假日日期并保存
- **THEN** 设置保存最新日期列表

#### Scenario: 非法时间

- **WHEN** 起止时间格式非法或开始不早于结束
- **THEN** 页面在提交前显示字段错误

### Requirement: Chatwoot 映射配置

协作设置 SHALL 允许配置 `chatwoot_team_id` 与 `chatwoot_assignee_id`，并随设置一起保存。

#### Scenario: 保存映射

- **WHEN** 有权限用户填写 team/assignee ID 并保存
- **THEN** 设置保存这两个字段

#### Scenario: 清空映射

- **WHEN** 用户清空字段并保存
- **THEN** 对应值为空

### Requirement: 手动创建接管

协作页面 SHALL 允许有权限用户按会话 ID 手动创建接管，并可填写原因。创建成功后 MUST 刷新接管记录；失败 MUST 显示错误。

#### Scenario: 创建成功

- **WHEN** 有权限用户提交合法会话 ID 与原因
- **THEN** 调用接管接口
- **AND** 接管记录列表刷新

#### Scenario: 缺少会话 ID

- **WHEN** 用户未填写会话 ID
- **THEN** 提交按钮不可用

#### Scenario: 创建失败

- **WHEN** 后端返回 404 或 409
- **THEN** 页面显示错误
- **AND** 保留输入

### Requirement: 协作设置权限

系统 SHALL 按 `handoff:manage` 控制设置保存、时间段/节假日编辑与手动接管入口；只读角色 MUST NOT 看到写操作。

#### Scenario: 只读用户

- **WHEN** 用户缺少 `handoff:manage`
- **THEN** 设置与手动接管只读或隐藏
- **AND** 不发起写请求
