# Spec Delta

## ADDED Requirements

### Requirement: 已发布消息触发 Agent Run

系统 SHALL 在入站消息完成解析与业务幂等之后，若渠道绑定了默认 Agent，则投递一次 Run 触发事件；未绑定时 MUST NOT 产生 Run。

#### Scenario: 渠道绑定了 Agent

- **WHEN** 入站消息被成功发布，且渠道存在默认 Agent
- **THEN** 投递一个包含消息、会话与 Agent 标识的触发事件
- **AND** 同一消息只投递一次

#### Scenario: 渠道未绑定 Agent

- **WHEN** 渠道没有默认 Agent
- **THEN** 不投递触发事件
- **AND** 消息仍按既有流程发布

#### Scenario: 消息已被处理过

- **WHEN** 业务幂等判定为重复消息
- **THEN** 不投递触发事件
- **AND** 不产生新的 Run
