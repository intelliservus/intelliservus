# Spec Delta

## ADDED Requirements

### Requirement: 人工出站消息与草稿采纳

系统 SHALL 持久化人工出站消息（`message_type=outgoing` 且发送者为人工），用于采纳识别；这类消息 MUST NOT 创建 Agent Run，MUST 把该会话待处理草稿标记 `adopted_manually`。

#### Scenario: 人工回复后采纳

- **WHEN** 收到人工出站消息且会话存在 `pending` 草稿
- **THEN** 草稿标记 `adopted_manually`
- **AND** 不创建新的 Agent Run

#### Scenario: 机器人自身消息

- **WHEN** 出站消息来自 `agent_bot`/`bot`/`system`
- **THEN** 只记录消息
- **AND** 不改变草稿状态

#### Scenario: 重复投递

- **WHEN** 同一条人工出站消息重复投递
- **THEN** 只处理一次
- **AND** 草稿状态保持不变
