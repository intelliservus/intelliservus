# web-console Specification

## ADDED Requirements

### Requirement: 协作页面工作空间上下文

协作页面 SHALL 基于明确选择的工作空间工作。平台管理员 MUST 先选择租户，再选择工作空间；租户管理员 SHALL 从本租户工作空间中选择。未选择工作空间时 MUST NOT 发起协作相关请求。

#### Scenario: 平台管理员选择工作空间

- **WHEN** 平台管理员打开协作页面
- **THEN** 先选择租户
- **AND** 再选择该租户下的工作空间

#### Scenario: 租户管理员选择工作空间

- **WHEN** 租户管理员打开协作页面
- **THEN** 只看到本租户的工作空间

#### Scenario: 尚未选择工作空间

- **WHEN** 用户尚未选择工作空间
- **THEN** 显示选择提示
- **AND** 不发起协作相关请求

### Requirement: 接管记录

系统 SHALL 展示工作空间的接管记录，包括会话、原因、状态、请求方、尝试次数与最后错误。列表为空或失败 MUST 显示空态或可重试错误。

#### Scenario: 接管列表

- **WHEN** 用户选择工作空间
- **THEN** 显示接管记录

#### Scenario: 空列表

- **WHEN** 工作空间没有接管记录
- **THEN** 显示空态

### Requirement: A1 草稿处理

系统 SHALL 支持按会话 ID 查询草稿，并展示草稿内容与状态。有 `run:confirm` 权限的用户 MUST 能编辑内容后确认发送，或填写原因拒绝；确认/拒绝后 MUST 刷新草稿列表。

#### Scenario: 查询草稿

- **WHEN** 用户输入会话 ID
- **THEN** 显示该会话的草稿

#### Scenario: 确认发送

- **WHEN** 有权限用户修改内容并确认
- **THEN** 调用确认接口并发送
- **AND** 草稿状态刷新

#### Scenario: 拒绝草稿

- **WHEN** 有权限用户填写原因并拒绝
- **THEN** 草稿状态变为拒绝
- **AND** 原因被提交

#### Scenario: 缺少确认权限

- **WHEN** 用户没有 `run:confirm`
- **THEN** 不显示确认与拒绝入口

### Requirement: 接管设置

系统 SHALL 展示并允许有权限用户更新工作空间的接管设置：时区、手动离线、恢复策略、离线留言提示与期望回复。保存失败 MUST 保留输入并显示错误。

#### Scenario: 查看设置

- **WHEN** 用户选择工作空间
- **THEN** 显示当前接管设置

#### Scenario: 保存设置

- **WHEN** 有权限用户修改并保存
- **THEN** 设置更新成功

#### Scenario: 保存失败

- **WHEN** 后端返回参数错误
- **THEN** 页面显示错误
- **AND** 保留用户输入

### Requirement: 离线留言队列

系统 SHALL 按状态过滤离线留言，并允许有权限用户认领与关闭。认领/关闭 MUST 刷新列表。

#### Scenario: 过滤列表

- **WHEN** 用户选择状态
- **THEN** 只显示该状态的留言

#### Scenario: 认领

- **WHEN** 有权限用户认领留言
- **THEN** 留言状态变为已认领

#### Scenario: 关闭

- **WHEN** 有权限用户关闭留言
- **THEN** 留言状态变为已关闭

### Requirement: 工具审批

系统 SHALL 展示工作空间的待审批工具执行，并允许有 `tool:approve` 权限的用户批准或填写原因拒绝。审批 MUST 刷新列表；取消确认 MUST NOT 发请求。

#### Scenario: 审批列表

- **WHEN** 用户选择工作空间
- **THEN** 显示待审批执行与风险等级

#### Scenario: 批准

- **WHEN** 有权限用户批准
- **THEN** 执行恢复并刷新列表

#### Scenario: 拒绝

- **WHEN** 有权限用户填写原因并拒绝
- **THEN** 执行置为拒绝并刷新列表

### Requirement: 协作页面权限与错误

系统 SHALL 按 `handoff:read/manage`、`run:confirm`、`tool:approve` 控制操作入口；隐藏入口 MUST NOT 作为授权手段，后端 403 MUST 显示为错误。

#### Scenario: 只读用户

- **WHEN** 用户只有读权限
- **THEN** 不显示设置保存、草稿确认/拒绝、留言认领/关闭或审批入口

#### Scenario: 后端拒绝

- **WHEN** 操作被后端以 403 拒绝
- **THEN** 页面显示无权限错误
- **AND** 不把操作显示为成功
