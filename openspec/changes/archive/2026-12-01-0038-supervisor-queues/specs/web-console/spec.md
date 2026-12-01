# web-console Specification

## ADDED Requirements

### Requirement: 主管待办队列

系统 SHALL 提供待办中心，聚合接管、A1 草稿、离线留言、工具审批与失败 Run，并显示各类数量。用户选中待办项后 SHALL 在不粘贴 UUID 的情况下查看详情并执行对应操作；无待办 MUST 显示空态。队列项 SHALL 提供到 Chatwoot 会话的深链，链接不可构造时 MUST 提供复制会话 ID。

#### Scenario: 队列展示

- **WHEN** 客服主管打开待办中心
- **THEN** 按类别显示待处理数量与列表
- **AND** 只查询当前工作空间的数据

#### Scenario: 处理 A1 草稿

- **WHEN** 有 `run:confirm` 权限的用户选中待确认草稿
- **THEN** 可编辑后确认发送或填写原因拒绝
- **AND** 处理后队列刷新

#### Scenario: 处理工具审批

- **WHEN** 有 `tool:approve` 权限的用户选中待审批执行
- **THEN** 可批准或填写原因拒绝
- **AND** 风险等级可见

#### Scenario: 处理离线留言

- **WHEN** 有 `handoff:manage` 权限的用户选中离线留言
- **THEN** 可认领或关闭
- **AND** 队列刷新

#### Scenario: Chatwoot 深链

- **WHEN** 配置了 Chatwoot 基础地址与账号
- **THEN** 待办项可跳转到对应会话
- **AND** 未配置时提供复制会话 ID，而不是无效链接

#### Scenario: 空队列

- **WHEN** 当前没有待办项
- **THEN** 显示空态说明
- **AND** 不展示伪造数量
