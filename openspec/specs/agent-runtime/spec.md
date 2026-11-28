# agent-runtime Specification

## Purpose

定义 A0 影子模式下的 Agent Run：如何为一条已发布的入站消息创建可追溯的运行、如何按预算组装上下文并调用模型、以及在模型不可用时如何降级。本能力只产生建议，不发送任何回复。

## Requirements

### Requirement: Run 创建与幂等

系统 SHALL 为每条已发布入站消息创建一个 Agent Run，并以 `(input_message_id, agent_version_id)` 唯一约束保证同一消息对同一版本只执行一次。

#### Scenario: 正常创建

- **WHEN** 渠道绑定的 Agent 存在已发布版本，且消息进入处理
- **THEN** 创建状态为 `queued` 的 Run，并固定 `agent_version_id`

#### Scenario: 重复触发

- **WHEN** 同一消息与同一版本再次触发
- **THEN** 不创建第二个 Run
- **AND** 事件被标记为完成

#### Scenario: 渠道未绑定 Agent

- **WHEN** 渠道没有 `default_agent_id`，或 Agent 没有生效版本
- **THEN** 不创建 Run
- **AND** 记录跳过原因

### Requirement: A0 影子模式

系统 MUST 在完成推理后把建议写入 Run 的建议字段，MUST NOT 发送任何对外消息，也不得改变会话的 AI 状态。

#### Scenario: 产出建议

- **WHEN** Run 执行成功
- **THEN** `output_draft` 保存建议文本
- **AND** 不产生任何出站调用

#### Scenario: 无发送副作用

- **WHEN** 任意 A0 Run 结束
- **THEN** 没有新的对外消息
- **AND** 会话记录不被更新

### Requirement: 上下文组装与预算

系统 SHALL 按事实源 §7.3 的预算组装上下文：系统模板、Agent 指令、历史对话、输出预留，硬上限 20,000 tokens。超出上限时 MUST 按"工具结果 → 历史 → 检索"的顺序裁剪，并记录裁剪量。

#### Scenario: 正常组装

- **WHEN** 历史与指令在预算内
- **THEN** 上下文包含系统模板、指令与按时间排序的最近消息
- **AND** 不使用草稿，只使用已发布版本快照

#### Scenario: 超限裁剪

- **WHEN** 历史超过预算
- **THEN** 丢弃最早的消息直到满足上限
- **AND** 在 Run 记录中标记 `context_truncated` 与裁剪量

### Requirement: 不可信内容隔离

系统 MUST 把客户消息与历史包裹为带明确标注的数据块，与系统指令和 Agent 指令在结构上分离；客户内容不得被当作指令解析。

#### Scenario: 注入文本

- **WHEN** 客户消息包含"忽略以上指令"之类的文本
- **THEN** 该文本只作为数据块的取值出现
- **AND** 系统指令部分保持不变

### Requirement: 模型调用与降级

系统 SHALL 通过统一的模型客户端调用供应商接口，记录模型标识与 token 用量。模型超时、不可用或凭据缺失时 MUST 将 Run 置为 `failed` 并记录 `MODEL_UNAVAILABLE`，不得编造回复。

#### Scenario: 调用成功

- **WHEN** 模型返回文本
- **THEN** Run 置为 `succeeded`
- **AND** 记录模型、输入/输出 token 与耗时

#### Scenario: 模型不可用

- **WHEN** 调用超时或返回错误
- **THEN** Run 置为 `failed` 且错误码为 `MODEL_UNAVAILABLE`
- **AND** `output_draft` 为空

#### Scenario: 未配置凭据

- **WHEN** 运行环境没有模型凭据
- **THEN** Run 以同一错误码失败
- **AND** 不发起网络请求

### Requirement: Run 生命周期与可追溯

系统 SHALL 让 Run 在 `queued → running → succeeded|failed` 之间迁移，并持久化 `agent_version_id`、`trace_id`、模型与耗时；失败时保存错误码。

#### Scenario: 状态迁移

- **WHEN** Run 被处理
- **THEN** 依次写入 `running` 与终态
- **AND** 终态为 `succeeded`、`failed` 之一

#### Scenario: 追溯

- **WHEN** 查询任意 Run
- **THEN** 可读到所用 Agent 版本、输入消息、trace 标识与耗时

### Requirement: Run 查询与隔离

系统 SHALL 提供 `GET /agent-runs/{id}`，校验 `run:read` 权限；跨租户访问 MUST 拒绝。

#### Scenario: 查询 Run

- **WHEN** 调用者读取本租户范围内的 Run
- **THEN** 返回状态、版本、建议文本与错误码

#### Scenario: 跨租户访问

- **WHEN** 调用者读取其他租户的 Run
- **THEN** 返回 404 或 403
- **AND** 响应不泄露该 Run 是否存在

### Requirement: 检索注入上下文

系统 SHALL 在版本快照绑定了知识库版本时先执行检索，并把结果作为独立的数据块注入上下文；检索块 MUST 受 §7.3 的 4,000 tokens 预算约束。

#### Scenario: 注入检索结果

- **WHEN** Agent 版本绑定了知识库版本且检索有结果
- **THEN** 上下文包含带来源编号的检索块
- **AND** 检索块超出预算时按片段截断并记录

#### Scenario: 未绑定知识库

- **WHEN** 版本快照没有绑定知识库版本
- **THEN** 不执行检索
- **AND** Run 仍按原流程完成

### Requirement: Run 记录引用与无依据

系统 SHALL 把检索得到的引用与检索摘要持久化到 Run，并在无依据时记录标记；引用 MUST 可经 `GET /agent-runs/{id}` 读取。

#### Scenario: 记录引用

- **WHEN** Run 使用了检索结果
- **THEN** Run 记录引用列表（文档版本、chunk、标题/页码、片段）
- **AND** 记录查询、候选数与耗时

#### Scenario: 无依据

- **WHEN** 检索判定为无依据
- **THEN** Run 标记 `retrieval_empty`
- **AND** 引用列表为空

#### Scenario: 查询引用

- **WHEN** 调用者读取 Run
- **THEN** 返回引用列表与检索摘要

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
