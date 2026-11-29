# Spec Delta

## ADDED Requirements

### Requirement: AI 回复发送

系统 SHALL 以平台服务用户身份通过 Chatwoot 消息 API 发送 AI 回复，消息类型为 `outgoing` 且非私有；发送 MUST 经统一出站组件的 `platform` 档。发送结果 MUST 写入内部消息记录并关联会话与 Run。

#### Scenario: 发送公开回复

- **WHEN** 草稿通过发送门禁
- **THEN** 调用对应 Account/Conversation 的消息接口
- **AND** 写入出站消息记录并标记来源为 AI

#### Scenario: 上游不可用

- **WHEN** Chatwoot 超时或返回 5xx
- **THEN** 返回可重试错误
- **AND** 不重复创建公开消息

#### Scenario: 401/403

- **WHEN** Chatwoot 返回未授权
- **THEN** 标记为永久失败并告警
- **AND** 不自动重试

### Requirement: 草稿同步与标签

系统 SHALL 在 A1 创建草稿时写入 private note 并添加 `ai-draft` 标签；草稿被确认、拒绝或采纳后 MUST 移除该标签。同步失败 MUST 记录告警但不阻断草稿状态。

#### Scenario: 写 private note

- **WHEN** A1 草稿创建
- **THEN** 在会话写入包含草稿与运行摘要的私有备注
- **AND** 添加 `ai-draft` 标签

#### Scenario: 清理标签

- **WHEN** 草稿进入终态
- **THEN** 移除 `ai-draft` 标签
- **AND** 私有备注保留供追溯

#### Scenario: 标签同步失败

- **WHEN** Chatwoot 标签接口失败
- **THEN** 记录告警
- **AND** 草稿状态与发送不受影响
