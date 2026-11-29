# Spec Delta

## ADDED Requirements

### Requirement: A1 草稿生命周期

系统 MUST 在 A1 Run 成功且产出草稿时创建 `pending` 草稿，并把草稿同步为 Chatwoot private note 与 `ai-draft` 标签；MUST NOT 在人工确认前发送。草稿 MUST 支持确认、修改后确认与拒绝，所有操作写审计（记录操作者、修改 diff 与最终文本）。

#### Scenario: 生成待确认草稿

- **WHEN** A1 Run 成功并产出建议文本
- **THEN** 创建 `pending` 草稿
- **AND** Chatwoot 会话出现 private note 与 `ai-draft` 标签
- **AND** 未发送任何公开消息

#### Scenario: 确认发送

- **WHEN** 操作者确认草稿
- **THEN** 草稿进入发送门禁
- **AND** 发送成功后草稿标记 `sent`

#### Scenario: 修改后确认

- **WHEN** 操作者修改草稿文本后确认
- **THEN** 发送修改后的文本
- **AND** 审计记录原文、新文本与操作者

#### Scenario: 拒绝草稿

- **WHEN** 操作者拒绝草稿并提供原因
- **THEN** 草稿标记 `rejected` 并记录原因
- **AND** 不发送任何消息

#### Scenario: 重复确认

- **WHEN** 同一草稿被再次确认
- **THEN** 返回冲突或既有结果
- **AND** 不产生第二条公开回复

### Requirement: A2 自动回复

系统 SHALL 在 A2 Run 成功且回复在授权范围内时自动进入发送门禁；A2 MUST 与 A1 使用同一门禁与审计，MUST NOT 绕过身份、风险或接管检查。

#### Scenario: 授权内自动发送

- **WHEN** A2 Run 成功且满足发送门禁
- **THEN** 自动发送回复
- **AND** 草稿标记 `sent`

#### Scenario: 门禁拒绝

- **WHEN** A2 发送门禁任一检查失败
- **THEN** 不发送并记录原因
- **AND** 草稿保留为可人工处理的 `pending` 或标记失败

### Requirement: 发送前门禁

系统 MUST 在发送前重新校验 Run 状态为 `succeeded`、会话 `ai_status` 允许发送、`state_version` 与读取时一致、无人工接管标记，并满足 5 分钟内 AI 公开回复不超过 3 条；任一失败 MUST 放弃发送并记录原因。发送 MUST 通过 `state_version` CAS 占用发送权，保证同一草稿至多一次公开回复。

#### Scenario: 状态版本冲突

- **WHEN** 发送前会话 `state_version` 已变化
- **THEN** 放弃发送并记录并发冲突
- **AND** 不调用 Chatwoot

#### Scenario: 已人工接管

- **WHEN** 会话为 `pending_handoff` / `awaiting_human` / `human_processing`
- **THEN** 放弃发送
- **AND** 草稿保留供人工处理

#### Scenario: 连续回复超限

- **WHEN** 同一会话 5 分钟内 AI 公开回复已达 3 条
- **THEN** 放弃发送并记录限流原因
- **AND** 可选触发转人工

#### Scenario: 并发确认

- **WHEN** 两个确认请求同时到达
- **THEN** 只有一个获得发送权
- **AND** 另一个返回既有结果或冲突

### Requirement: 采纳与超时

系统 SHALL 在收到人工出站消息时把该会话待处理草稿标记 `adopted_manually` 且不再发送；草稿超过配置时长（默认 30 分钟）未处理 MUST 标记 `expired`，并可通过通知器提醒。

#### Scenario: 人工直接回复

- **WHEN** Chatwoot 出现人工出站消息且存在 `pending` 草稿
- **THEN** 草稿标记 `adopted_manually`
- **AND** 后续确认不再发送

#### Scenario: 草稿超时

- **WHEN** 草稿超过 30 分钟未处理
- **THEN** 标记 `expired`
- **AND** 确认请求返回冲突

### Requirement: 草稿查询与权限

系统 SHALL 提供按 Run 与会话查询草稿的接口，并校验 `run:read`（查询）与新增的 `run:confirm`（确认/拒绝）；跨租户访问 MUST 拒绝。

#### Scenario: 查询草稿

- **WHEN** 调用者读取本租户 Run 的草稿
- **THEN** 返回状态、文本、操作者与时间
- **AND** 不返回其他租户的数据

#### Scenario: 缺少确认权限

- **WHEN** 调用者没有 `run:confirm`
- **THEN** 返回 403 `AUTH_FORBIDDEN`
- **AND** 写入拒绝审计

### Requirement: 发送结果记录

系统 SHALL 在发送后写入消息记录与会话状态（`ai_replied`），发送失败按可重试/永久分类记录错误码；MUST NOT 因 Chatwoot 同步失败而重复发送公开消息。

#### Scenario: 发送成功

- **WHEN** Chatwoot 接受消息
- **THEN** 写入出站消息记录、`ai_status=ai_replied` 与审计
- **AND** 草稿标记 `sent`

#### Scenario: 发送失败

- **WHEN** Chatwoot 返回限流、5xx 或超时
- **THEN** 记录可重试错误且不重复公开发送
- **AND** 会话置为 `error` 或保留待人工处理
