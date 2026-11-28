# Spec Delta

## ADDED Requirements

### Requirement: 模型调用经网关并归属 Run

系统 SHALL 通过模型网关发起 Run 的模型调用，并在用量记录中带上 `agent_run_id`；网关不可用时 MUST 按既有降级路径让 Run 失败。

#### Scenario: Run 调用记录归属

- **WHEN** Run 调用模型成功
- **THEN** 用量记录包含该 Run 的标识
- **AND** Run 保存模型与 token 用量

#### Scenario: 网关不可用

- **WHEN** 网关返回模型不可用
- **THEN** Run 置为 `failed` 且错误码为 `MODEL_UNAVAILABLE`
- **AND** 不产生草稿
