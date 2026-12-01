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

### Requirement: Run 完成后的接管判定

系统 SHALL 在 Run 结束后、生成草稿或发送前评估确定性接管规则；命中时 MUST 触发接管并跳过草稿生成与发送，未命中时保持既有 A1/A2 行为。

#### Scenario: 命中规则

- **WHEN** Run 结果为无依据、连续工具失败、身份不足或高风险拒绝
- **THEN** 触发接管
- **AND** 不创建回复草稿、不发送

#### Scenario: 未命中规则

- **WHEN** Run 正常完成且无接管条件
- **THEN** 按自治等级生成草稿或自动发送

#### Scenario: 接管后静默

- **WHEN** 会话处于 `pending_handoff`/`awaiting_human`/`human_processing`
- **THEN** 后续 Run 不产生公开回复
- **AND** 发送门禁返回拒绝原因

### Requirement: Run 租约与心跳

系统 SHALL 在领取 Run 时写入租约（默认 60 秒）并递增 `fencing_token`；执行期间 MUST 每 10 秒续租。续租失败（token 不匹配或 Run 已取消）时 MUST 立即停止执行且不写终态。

#### Scenario: 正常领取

- **WHEN** Worker 领取 `queued` Run
- **THEN** Run 进入 `running`、写入 `locked_by`/`lease_until`
- **AND** `fencing_token` 递增并返回给执行者

#### Scenario: 心跳续租

- **WHEN** 执行时间超过租约
- **THEN** 每 10 秒续租
- **AND** 续租使用当前 `fencing_token`

#### Scenario: 续租失败

- **WHEN** Run 已被接管或取消
- **THEN** 心跳停止
- **AND** 执行者放弃后续写入

### Requirement: Fencing 写入

系统 MUST 在所有 Run 终态与工具摘要写入中带 `fencing_token` 条件；影响 0 行时 MUST 记录 `RUN_STALE_WRITE` 并放弃草稿、审批与发送等副作用。

#### Scenario: 过期写入被拒

- **WHEN** 旧执行者在接管后尝试写 `succeeded`
- **THEN** 更新影响 0 行
- **AND** 记录 `RUN_STALE_WRITE`
- **AND** 不产生草稿或公开回复

#### Scenario: 当前执行者写入

- **WHEN** token 匹配
- **THEN** 终态正常写入

### Requirement: 单会话单运行

系统 MUST 保证同一会话任意时刻最多一个 `running` Run；并发领取 MUST 由数据库约束拒绝多余执行。

#### Scenario: 并发领取

- **WHEN** 同一会话的两个 Run 同时被领取
- **THEN** 只有一个进入 `running`
- **AND** 另一个保持 `queued` 或按竞态策略处理

### Requirement: 取消与接管

系统 SHALL 提供 `POST /agent-runs/{id}/cancel`（`run:cancel`）；取消与接管 MUST 在同一事务内取消未完成 Run、递增 `fencing_token` 并写审计。取消后 MUST NOT 产生公开回复。

#### Scenario: 主动取消

- **WHEN** 有权限的调用者取消运行中的 Run
- **THEN** Run 进入 `cancelled`
- **AND** 在途执行者的写入被 fencing 拒绝

#### Scenario: 接管取消

- **WHEN** 会话被接管
- **THEN** 未完成 Run 被取消且 token 递增
- **AND** 接管后无 AI 公开回复

### Requirement: 过期 Run 回收

系统 SHALL 在 Worker 启动与周期任务中回收 `lease_until` 已过期的 `running` Run：置为 `failed`、错误码 `RUN_TIMEOUT`、`fencing_token+1`；MUST NOT 自动重试。

#### Scenario: 回收卡死 Run

- **WHEN** Run 的租约过期且仍为 `running`
- **THEN** 回收为 `failed`/`RUN_TIMEOUT`
- **AND** 通知会话按策略进入 `error` 或接管

#### Scenario: 不自动重试

- **WHEN** Run 因租约过期失败
- **THEN** 不创建新的 Run
- **AND** 由客户新消息或人工处理推进

### Requirement: 并发不变量测试

系统 MUST 以自动化测试覆盖 INV-01~05：50 并发消息、接管与完成竞态、暂停 Worker 后租约接管、重复投递、状态迁移 CAS 静态检查与并发更新。

#### Scenario: INV-01

- **WHEN** 同一会话并发注入 50 条消息
- **THEN** `count(running) ≤ 1`

#### Scenario: INV-03

- **WHEN** 暂停执行者并让租约过期后被接管
- **THEN** 旧执行者的写入被拒
- **AND** 新执行者写入成功

#### Scenario: INV-05

- **WHEN** 静态扫描 `agent_runs`/`conversations` 的 UPDATE
- **THEN** 必须包含 fencing 或 state_version 条件
- **AND** 并发更新测试只允许一个成功

### Requirement: Run 列表查询

系统 SHALL 提供 `GET /workspaces/{id}/agent-runs`，按创建时间倒序返回工作空间的 Run。分页 MUST 使用 cursor + limit；SHALL 支持 `conversation_id` 与 `state` 过滤。权限 MUST 校验 `run:read`，跨租户/跨工作空间 MUST 不可见。

#### Scenario: 默认列表

- **WHEN** 有权限用户请求工作空间 Run 列表
- **THEN** 返回按创建时间倒序的 Run 摘要
- **AND** 提供 `next_cursor`（如有更多）

#### Scenario: 过滤

- **WHEN** 请求携带 `conversation_id` 或 `state`
- **THEN** 只返回满足条件的 Run

#### Scenario: 翻页

- **WHEN** 请求携带上一页返回的 cursor
- **THEN** 返回下一页且不重复上一页记录

#### Scenario: 隔离

- **WHEN** 用户请求其他租户或工作空间的 Run
- **THEN** 返回空列表或 404
- **AND** 不泄露资源存在性

### Requirement: 工作空间待确认草稿列表

系统 SHALL 提供按工作空间查询草稿的只读接口，支持 `state` 过滤、`limit` 与 cursor 分页，按创建时间倒序返回。查询 MUST 校验 `run:read` 与工作空间范围；跨租户或越权访问 MUST 返回未找到或拒绝，且不得泄露其他租户数据。

#### Scenario: 查询待确认草稿

- **WHEN** 有权限用户请求本工作空间的 `state=pending` 草稿
- **THEN** 返回草稿文本、会话、Run、来源自治级别、状态与时间
- **AND** 只包含本工作空间数据

#### Scenario: 分页

- **WHEN** 结果超过 limit
- **THEN** 返回 `next_cursor`
- **AND** 使用该 cursor 能继续读取下一页且不重复

#### Scenario: 跨租户访问

- **WHEN** 用户请求其他租户或无权访问的工作空间
- **THEN** 返回未找到或拒绝
- **AND** 不返回任何草稿内容

#### Scenario: 空结果

- **WHEN** 工作空间没有符合条件的草稿
- **THEN** 返回空列表与空的 `next_cursor`
