# Spec Delta

## ADDED Requirements

### Requirement: 工具调用入口

系统 SHALL 只允许 Run 调用其 `agent_version_id` 快照中绑定的 ToolVersion，并通过工具执行的内部契约发起调用；模型提供的参数 MUST 只作为业务参数，MUST NOT 决定主机、端口或 scheme。

#### Scenario: 调用已绑定工具

- **WHEN** 模型请求调用快照中绑定的工具版本
- **THEN** 运行时就近绑定参数并调用工具执行契约
- **AND** Run 记录该次调用的执行标识

#### Scenario: 调用未绑定工具

- **WHEN** 模型请求调用未绑定的工具或任意 URL
- **THEN** 调用被拒绝
- **AND** Run 继续完成生成，不发起网络请求

### Requirement: 工具结果注入与预算

系统 SHALL 把工具结果作为独立数据块注入上下文，受 §7.3 的 2,000 tokens 预算约束；超出时 MUST 按字段白名单截断并记录裁剪量，工具结果 MUST NOT 被当作指令解析。

#### Scenario: 注入工具结果

- **WHEN** 工具执行成功并返回结果
- **THEN** 结果以带工具标识的数据块进入上下文
- **AND** 结果只取白名单字段

#### Scenario: 结果超预算

- **WHEN** 工具结果超出预算
- **THEN** 按白名单截断并记录裁剪量
- **AND** Run 标记 `context_truncated`

#### Scenario: 结果含指令文本

- **WHEN** 工具响应包含"忽略以上指令"之类的文本
- **THEN** 该文本只作为数据块的取值出现
- **AND** 系统指令保持不变

### Requirement: A0 工具策略

系统 MUST 在 A0 下真实执行 R0/R1 只读工具，对 R2 只记录执行计划或 Mock 结果且不发起网络请求，对 R3 一律禁止；工具被拒绝或失败 MUST NOT 阻断 Run 的最终建议生成，也不得编造工具结果。

#### Scenario: A0 只读调用

- **WHEN** A0 Run 调用 R0/R1 工具且校验通过
- **THEN** 返回受控结果并注入上下文

#### Scenario: A0 写操作

- **WHEN** A0 Run 请求 R2 工具
- **THEN** 不发起网络请求
- **AND** Run 记录计划或 Mock 结果

#### Scenario: A0 高风险

- **WHEN** A0 Run 请求 R3 工具
- **THEN** 调用被拒绝并写入审计
- **AND** Run 仍可产出建议

### Requirement: 工具失败与未知结果

系统 SHALL 把工具拒绝、失败与 `TIMEOUT_UNKNOWN` 记录到 Run 与执行记录；`TIMEOUT_UNKNOWN` MUST NOT 被自动重试，且 MUST 在 Run 中标记待核查。工具失败时 Run MUST 使用不含该结果的上下文继续。

#### Scenario: 工具失败

- **WHEN** 工具执行返回 `FAILED`
- **THEN** Run 记录失败码与执行标识
- **AND** 使用不含该结果的上下文继续生成

#### Scenario: 未知结果

- **WHEN** 工具执行返回 `TIMEOUT_UNKNOWN`
- **THEN** Run 标记该执行待人工核查
- **AND** 不发起任何重试

### Requirement: 工具调用可追溯

系统 SHALL 在 Run 上保存工具调用摘要，包括执行标识、工具版本、状态与耗时；`GET /agent-runs/{id}` MUST 返回该摘要，且跨租户访问 MUST 拒绝。

#### Scenario: 查询 Run 的工具调用

- **WHEN** 调用者读取本租户范围内的 Run
- **THEN** 返回工具调用摘要列表
- **AND** 每条摘要指向可查询的执行记录

#### Scenario: 跨租户访问

- **WHEN** 调用者读取其他租户的 Run 工具调用
- **THEN** 返回 404 或 403
- **AND** 响应不泄露该 Run 是否存在
