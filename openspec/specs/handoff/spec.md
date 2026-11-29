# handoff Specification

## Purpose

定义平台如何把会话转交人工、如何与 Chatwoot 同步状态与标签、如何按工作时间判定离线并记录离线留言，以及人工结束后如何恢复或保持静默。本能力不实现客服在线状态与外部工单集成。

## Requirements

### Requirement: 接管触发规则

系统 SHALL 用确定性规则触发接管：检索无依据、工具连续失败、身份不足、高风险工具被拒、客户明确要求转人工；MUST NOT 依赖模型自评。手动 API 与规则触发 MUST 走同一接管流程。

#### Scenario: 无依据触发

- **WHEN** Run 结束且检索判定为无依据
- **THEN** 触发接管并记录原因 `no_evidence`
- **AND** 不生成公开回复

#### Scenario: 身份不足触发

- **WHEN** 工具执行因 `IDENTITY_INSUFFICIENT` 被拒
- **THEN** 触发接管并记录原因 `identity_insufficient`

#### Scenario: 客户要求转人工

- **WHEN** 客户消息明确要求人工客服
- **THEN** 触发接管并记录原因 `customer_request`

#### Scenario: 手动触发

- **WHEN** 有权限的调用者请求接管
- **THEN** 走与规则触发相同的状态迁移与同步
- **AND** 记录操作者

### Requirement: 接管记录与状态迁移

系统 MUST 在接管时以 CAS 把会话置为 `pending_handoff` 并递增 `state_version`，创建 Handoff 记录（原因、摘要、上下文引用），并取消该会话未完成的 Run。迁移失败（并发冲突）MUST 返回冲突且不重复创建 Handoff。

#### Scenario: 创建 Handoff

- **WHEN** 接管被触发
- **THEN** 会话进入 `pending_handoff`
- **AND** 写入 Handoff 记录与摘要
- **AND** 未完成 Run 被置为 `cancelled`

#### Scenario: 并发触发

- **WHEN** 同一会话同时收到两次接管请求
- **THEN** 只创建一个有效 Handoff
- **AND** 另一个返回既有结果或冲突

#### Scenario: 摘要内容

- **WHEN** 读取 Handoff
- **THEN** 摘要包含问题摘要、身份等级、工具调用摘要与未解决项
- **AND** 不包含凭证或完整消息正文

### Requirement: Chatwoot 接管同步

系统 SHALL 通过 outbox 异步同步接管：添加 `ai-handoff` 标签、把会话置为 `open`、写摘要 private note；仅当 Workspace 配置了团队或客服 ID 时才分配。同步成功 MUST 把会话迁移到 `awaiting_human`；失败 MUST 保持 `pending_handoff` 并按退避重试，超过上限告警。

#### Scenario: 同步成功

- **WHEN** 同步任务成功
- **THEN** 会话为 `awaiting_human`
- **AND** Chatwoot 出现标签与摘要
- **AND** Handoff 标记已同步

#### Scenario: 未配置分配目标

- **WHEN** Workspace 没有团队/客服 ID
- **THEN** 跳过分配
- **AND** 其余同步动作正常执行

#### Scenario: 同步失败

- **WHEN** Chatwoot 返回可重试错误
- **THEN** 会话保持 `pending_handoff`
- **AND** 任务按退避重试并记录错误

### Requirement: 反向同步与 AI 静默

系统 SHALL 根据 Webhook 的会话事件同步人工状态：出现人工 assignee 时把会话置为 `human_processing`；会话 resolved/closed 时按恢复策略处理。`pending_handoff`、`awaiting_human`、`human_processing` 下 MUST NOT 产生 AI 公开回复。

#### Scenario: 人工接起

- **WHEN** Webhook 显示会话被分配给人工
- **THEN** 会话进入 `human_processing`
- **AND** 后续 Run 不发送任何公开回复

#### Scenario: 机器人 assignee

- **WHEN** assignee 类型为 `agent_bot`
- **THEN** 不视为人工接管

#### Scenario: 会话关闭

- **WHEN** Webhook 显示会话 resolved/closed
- **THEN** 会话进入 `human_closed` 并按恢复策略迁移

### Requirement: 恢复策略

系统 SHALL 支持 Workspace 级恢复策略：`resume_ai` 在人工结束后允许下一条客户消息触发新 Run；`stay_silent`（默认）保持人工模式直到显式恢复或关闭。

#### Scenario: resume_ai

- **WHEN** 人工结束且策略为 `resume_ai`
- **THEN** 下一条客户消息按正常流程创建 Run

#### Scenario: stay_silent

- **WHEN** 人工结束且策略为 `stay_silent`
- **THEN** 客户新消息只记录
- **AND** 不创建 Run

### Requirement: 工作时间与离线判定

系统 SHALL 支持 Workspace 配置时区、每周工作时间、节假日与手动离线开关；在非工作时段或手动离线时判定为离线。未配置时 MUST 视为 7×24 在线，避免影响既有行为。

#### Scenario: 工作时段内

- **WHEN** 当前时间落在配置的时段且不在节假日
- **THEN** 判定为在线

#### Scenario: 非工作时段

- **WHEN** 当前时间不在任何时段或属于节假日
- **THEN** 判定为离线

#### Scenario: 未配置

- **WHEN** Workspace 没有工作时间配置
- **THEN** 视为在线
- **AND** 不产生离线留言

### Requirement: 离线留言与队列

系统 SHALL 在离线状态下告知客户并记录离线留言（联系方式、问题描述、上下文引用），进入 `pending` 待处理队列；提供列表、认领与关闭接口，留言默认保留 30 天。

#### Scenario: 离线留资

- **WHEN** 离线时客户请求人工或业务操作
- **THEN** 返回离线提示
- **AND** 创建 `pending` 离线留言

#### Scenario: 认领

- **WHEN** 客服认领留言
- **THEN** 状态为 `claimed` 并记录认领人
- **AND** 其他客服不可重复认领

#### Scenario: 关闭与保留

- **WHEN** 留言被关闭或超过 30 天
- **THEN** 不再出现在待处理队列
- **AND** 数据按保留策略清理

### Requirement: 授权与审计

接管与离线留言接口 MUST 校验 `handoff:read` / `handoff:manage`；跨租户访问 MUST 拒绝。接管触发、同步结果、人工接起与恢复决策 MUST 写审计。

#### Scenario: 缺少权限

- **WHEN** 调用者没有对应权限
- **THEN** 返回 403 `AUTH_FORBIDDEN`
- **AND** 写入拒绝审计

#### Scenario: 跨租户访问

- **WHEN** 调用者访问其他租户的 Handoff 或离线留言
- **THEN** 返回 404 或 403
- **AND** 响应不泄露资源是否存在
