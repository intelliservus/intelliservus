# Spec Delta

## ADDED Requirements

### Requirement: 联系人持久化

系统 SHALL 在已映射渠道的入站消息与 `contact.created` / `contact.updated` 事件上建立或更新 `support_contacts`，以 `(channel_id, external_contact_id)` 唯一；联系人 MUST 归属租户与工作空间，跨渠道 MUST NOT 自动合并。

#### Scenario: 入站消息建立联系人

- **WHEN** 已映射渠道收到客户消息且联系人尚不存在
- **THEN** 创建 `support_contacts` 记录并关联渠道
- **AND** 消息与 Run 处理继续

#### Scenario: 联系人事件更新

- **WHEN** 收到 `contact_updated` 事件且外部标识已存在
- **THEN** 更新可变的展示属性与标识集合
- **AND** 不改变已有身份链接

#### Scenario: 缺少 sender 标识

- **WHEN** 入站消息没有可用的 `external_contact_id`
- **THEN** 不创建联系人
- **AND** 消息处理继续且身份判定按 T0 处理

#### Scenario: 跨租户隔离

- **WHEN** 不同租户的两个渠道使用相同的上游 contact ID
- **THEN** 生成互不可见的联系人记录
- **AND** 任一租户无法读取另一租户的联系人
