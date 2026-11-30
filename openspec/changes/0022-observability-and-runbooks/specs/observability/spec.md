# observability Specification

## Purpose

定义单次 Agent Run 的可追溯读模型：以 Run 为入口还原 Webhook 投递、标准事件、消息处理、会话状态、模型调用、检索、工具执行与发送结果。本能力不负责指标采集、告警或外部可观测平台接入。

## ADDED Requirements

### Requirement: Run 全链路追溯

系统 SHALL 提供 `GET /agent-runs/{id}/trace`，按 Run 聚合以下各段：Webhook 投递与标准事件、入站消息与处理记录、会话状态、Run 基本信息、模型调用、检索引用、工具执行、回复草稿与发送消息。权限 MUST 校验 `run:read`，跨租户访问 MUST 返回 404。

#### Scenario: 成功回复的全链路

- **WHEN** 调用者读取一条已成功发送回复的 Run 的 Trace
- **THEN** 响应包含 webhook、message、processing、conversation、run、modelCalls、retrieval、tools、delivery 各段
- **AND** `delivery.outboundMessageId` 指向实际写入的 `support.messages`

#### Scenario: 历史或缺失段

- **WHEN** Run 由内部调用产生或历史数据缺少入站记录
- **THEN** 缺失段返回 `null` 或空数组
- **AND** 接口仍返回 200

#### Scenario: 跨租户读取

- **WHEN** 调用者读取其他租户的 Run Trace
- **THEN** 返回 404
- **AND** 响应不泄露该 Run 是否存在

#### Scenario: 不泄露正文与凭证

- **WHEN** 返回 Trace
- **THEN** 只包含标识、摘要、状态与耗时
- **AND** 不包含消息正文、凭证或完整 URL

### Requirement: 审计日志查询

系统 SHALL 提供 `GET /audit-logs`，权限 MUST 校验 `audit:read`，分页 MUST 使用 cursor + limit（禁止 offset），排序 MUST 为 `created_at DESC, id DESC`。平台 scope 可读取全量；租户 scope MUST 只能读取本租户记录。响应 SHOULD 支持 action、decision、resourceType、actorId 与时间范围过滤。

#### Scenario: 分页读取

- **WHEN** 调用者传入 limit 与 cursor
- **THEN** 返回不超过 limit 的审计记录
- **AND** 有后续记录时返回 `next_cursor`

#### Scenario: 跨租户不可见

- **WHEN** 租户用户查询审计日志
- **THEN** 只返回本租户记录
- **AND** 不泄露其他租户条数或存在性

#### Scenario: 非法 cursor

- **WHEN** cursor 无法解码或格式不符合当前排序
- **THEN** 返回 400 `PARAM_INVALID`

#### Scenario: 过滤

- **WHEN** 调用者按 action、decision、resourceType、actorId 或时间范围过滤
- **THEN** 只返回满足全部条件的记录
