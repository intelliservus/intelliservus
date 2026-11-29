# channel-mapping Specification

## Purpose

定义平台如何把 Workspace 与 Chatwoot Account / Inbox 建立可追溯的映射、如何通过 Platform API 自动开通账号，以及映射建立后如何让已接收的事件归属到正确租户。本能力不管理人工客服账号，也不决定是否回复。

## Requirements

### Requirement: Workspace 与 Chatwoot Account 绑定

系统 MUST 保证一个 Workspace 最多绑定一个 Chatwoot Account，同一 Account 不得被多个 Workspace 绑定。绑定关系 MUST 带租户归属并受租户隔离约束。

#### Scenario: 绑定成功

- **WHEN** 租户管理员为自己的 Workspace 绑定一个未被占用的 Account
- **THEN** 绑定记录保存成功
- **AND** 绑定结果包含 account 的外部标识与本租户归属

#### Scenario: Account 已被其他 Workspace 占用

- **WHEN** 待绑定的 Account 已存在映射
- **THEN** 返回 409 `RESOURCE_CONFLICT`
- **AND** 不修改任何现有映射

#### Scenario: 跨租户绑定

- **WHEN** 请求中的 Workspace 不属于调用者的租户范围
- **THEN** 返回 404 或 403
- **AND** 不创建映射

### Requirement: 渠道映射

系统 SHALL 以 `(workspace_id, inbox_id)` 唯一标识渠道；创建渠道时 MUST 校验该 inbox 属于本 Workspace 已绑定的 Account。

#### Scenario: 创建渠道

- **WHEN** 已绑定 Account 后为其中的 inbox 建立渠道
- **THEN** 返回 201 与渠道标识
- **AND** 渠道列表中出现该 inbox

#### Scenario: Inbox 不属于已绑定 Account

- **WHEN** 请求绑定的 inbox 不在本 Workspace 的 Account 内
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不创建渠道

#### Scenario: 重复映射同一 Inbox

- **WHEN** 同一 `(workspace_id, inbox_id)` 第二次创建
- **THEN** 返回 409 `RESOURCE_CONFLICT`

#### Scenario: 列表只返回本工作空间

- **WHEN** 查询某 Workspace 的渠道列表
- **THEN** 结果只包含该 Workspace 的渠道
- **AND** 不含其他租户或其他 Workspace 的数据

### Requirement: 自动开通编排

系统 SHALL 按 Account → User → AccountUser → Inbox → Webhook 的固定顺序开通，并在调用上游前先落一条 `provisioning` 状态的映射记录。重入时 MUST 复用已完成步骤，不得重复创建 Account。

#### Scenario: 首次开通成功

- **WHEN** 租户管理员为尚无 Account 的 Workspace 发起开通
- **THEN** 上游依次创建 Account、User、AccountUser、Inbox 与 Webhook
- **AND** 映射状态变为 `active`

#### Scenario: 在中间步骤失败后重入

- **WHEN** 上一次开通在 Account 成功后中断，随后再次发起
- **THEN** 系统复用已创建的 Account
- **AND** 继续后续步骤而不新建第二个 Account

#### Scenario: 上游不支持 Platform API

- **WHEN** Platform API 返回 404 或权限不足
- **THEN** 映射标记为需要人工处理
- **AND** 响应提示可改为手工登记已有 Account

### Requirement: 开通失败与重试

失败的开通 MUST 记录失败步骤、错误分类与下次重试时间。Worker MUST 在到期后自动重试，且不得重复执行已成功的步骤。

#### Scenario: 到期自动重试成功

- **WHEN** `sync_failed` 的映射到达重试时间
- **THEN** Worker 重新执行剩余步骤
- **AND** 成功后状态变为 `active`

#### Scenario: 持续失败

- **WHEN** 重试仍失败
- **THEN** 保留失败步骤与最后一次错误分类
- **AND** 记录新的重试时间

### Requirement: 手工登记已有 Account

系统 SHALL 支持登记运营预建的 Account（ADR-012 方案 C）：MUST 校验该 Account 在 Chatwoot 存在且未被占用，然后建立映射。

#### Scenario: 登记成功

- **WHEN** 运营提供一个存在且未占用的 Account 标识
- **THEN** 系统建立映射并立即可用于解析

#### Scenario: Account 已被占用

- **WHEN** 提供的 Account 已映射到其他 Workspace
- **THEN** 返回 409 `RESOURCE_CONFLICT`

#### Scenario: Account 不存在

- **WHEN** 上游查不到该 Account
- **THEN** 返回 400 `PARAM_INVALID` 且不创建映射

### Requirement: 映射解析

系统 MUST 只从映射表解析。事件携带 inbox 时 MUST 精确匹配到该 inbox 的渠道；携带的 inbox 未映射时 MUST 返回未解析，不得退化为仅按 account 归属。不携带 inbox 的元数据事件 MAY 只解析到 tenant 与 workspace。

#### Scenario: Inbox 已映射

- **WHEN** 事件的 account 与 inbox 都能在映射表中找到
- **THEN** 返回对应的 tenant、workspace 与 channel

#### Scenario: Inbox 未映射

- **WHEN** account 已映射但事件所属 inbox 没有渠道记录
- **THEN** 返回未解析
- **AND** 事件保持 `pending_mapping`

#### Scenario: 不携带 Inbox 的元数据事件

- **WHEN** 事件只有 account 而没有 inbox
- **THEN** 允许解析出 tenant 与 workspace，channel 为空
- **AND** 事件仍可被发布到元数据流

#### Scenario: payload 携带伪造租户标识

- **WHEN** 请求体中包含 `tenant_id` 或 `workspace_id`
- **THEN** 系统忽略该字段，只使用映射表结果

### Requirement: 待映射事件回填

映射变为 `active` 后，系统 SHALL 把该映射范围内处于 `pending_mapping` 的既有事件重新入队处理。回填 MUST 幂等：重复触发不得产生重复处理记录。

#### Scenario: 回填使事件离开待映射状态

- **WHEN** 一个已有 `pending_mapping` 事件的 Account 完成映射
- **THEN** 该事件被重新处理
- **AND** 状态不再停留于 `pending_mapping`

#### Scenario: 重复触发回填

- **WHEN** 同一映射的回填被触发两次
- **THEN** 不产生重复的处理记录
- **AND** 已发布的事件不被重复处理

#### Scenario: 映射范围外的事件

- **WHEN** 回填运行时存在其他 Account 的 `pending_mapping` 事件
- **THEN** 这些事件不受影响

### Requirement: 渠道密钥的加密存储

Webhook secret MUST 以信封加密存储，解密密钥来自环境变量且与数据库分离。secret MUST NOT 出现在日志、响应或前端。轮换 MUST 支持新旧密钥并存的重叠验证窗口。

#### Scenario: 开通后密钥可用

- **WHEN** 开通流程创建了账户级 Webhook
- **THEN** 系统能解出该 Account 的 secret 用于验签
- **AND** 投递验签成功

#### Scenario: 日志与响应不泄露

- **WHEN** 开通、查询或验签发生
- **THEN** 日志与响应中不出现 secret、密文或解密密钥

#### Scenario: 轮换期间旧密钥仍有效

- **WHEN** 密钥轮换后旧 secret 仍在上游有效
- **THEN** 系统在重叠窗口内同时接受新旧 secret

### Requirement: 渠道管理的授权与隔离

渠道端点 MUST 校验 `channel:read` 或 `channel:manage`。跨租户访问 MUST 拒绝；平台角色 MAY 跨租户操作，但仍受资源存在性与映射唯一性约束。

#### Scenario: 缺少权限

- **WHEN** 调用者没有对应权限点
- **THEN** 返回 403 `AUTH_FORBIDDEN`
- **AND** 写入 `decision = deny` 的审计记录

#### Scenario: 跨租户读取

- **WHEN** 租户用户请求其他租户的渠道
- **THEN** 返回 404 或 403
- **AND** 响应不泄露该资源是否存在

#### Scenario: 平台角色跨租户操作

- **WHEN** 平台管理员对任意 Workspace 操作渠道
- **THEN** 操作被允许
- **AND** 映射唯一性约束仍然生效

### Requirement: 渠道绑定默认 Agent

系统 SHALL 允许渠道绑定本 Workspace 中已发布版本的 Agent。绑定 MUST 拒绝其他租户、未发布版本或已归档的 Agent。

#### Scenario: 绑定成功

- **WHEN** 调用者为渠道指定本 Workspace 中已发布的 Agent
- **THEN** 渠道记录保存 `default_agent_id`
- **AND** 后续读取渠道时返回该绑定

#### Scenario: Agent 尚未发布

- **WHEN** 指定的 Agent 没有生效版本
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 渠道绑定保持不变

#### Scenario: 跨租户 Agent

- **WHEN** 指定的 Agent 不属于渠道所在 Workspace 的租户
- **THEN** 返回 404 或 403
- **AND** 不泄露该 Agent 是否存在

#### Scenario: 已归档 Agent

- **WHEN** 指定的 Agent 已归档
- **THEN** 返回 409 `RESOURCE_CONFLICT`
- **AND** 渠道绑定保持不变

### Requirement: AI 回复发送

系统 SHALL 以平台服务用户身份通过 Chatwoot 消息 API 发送 AI 回复，消息类型为 `outgoing` 且非私有；发送 MUST 经统一出站组件的 `platform` 档。发送结果 MUST 写入内部消息记录并关联会话与 Run。

#### Scenario: 发送公开回复

- **WHEN** 草稿通过发送门禁
- **THEN** 调用对应 Account/Conversation 的消息接口
- **AND** 写入出站消息记录并标记来源为 AI

#### Scenario: 上游不可用

- **WHEN** Chatwoot 超时或返回 5xx
- **THEN** 返回可重试错误
- **AND** 不重复创建公开消息

#### Scenario: 401/403

- **WHEN** Chatwoot 返回未授权
- **THEN** 标记为永久失败并告警
- **AND** 不自动重试

### Requirement: 草稿同步与标签

系统 SHALL 在 A1 创建草稿时写入 private note 并添加 `ai-draft` 标签；草稿被确认、拒绝或采纳后 MUST 移除该标签。同步失败 MUST 记录告警但不阻断草稿状态。

#### Scenario: 写 private note

- **WHEN** A1 草稿创建
- **THEN** 在会话写入包含草稿与运行摘要的私有备注
- **AND** 添加 `ai-draft` 标签

#### Scenario: 清理标签

- **WHEN** 草稿进入终态
- **THEN** 移除 `ai-draft` 标签
- **AND** 私有备注保留供追溯

#### Scenario: 标签同步失败

- **WHEN** Chatwoot 标签接口失败
- **THEN** 记录告警
- **AND** 草稿状态与发送不受影响

### Requirement: 接管同步的 Chatwoot 操作

系统 SHALL 为接管提供标签、会话状态、摘要 private note 与可选分配的 Chatwoot 操作；所有请求经统一出站组件的 `platform` 档，错误按可重试/永久分类返回。

#### Scenario: 添加接管标签

- **WHEN** 接管同步执行
- **THEN** 会话添加 `ai-handoff` 标签
- **AND** 状态置为 `open`

#### Scenario: 可选分配

- **WHEN** 配置了团队或客服 ID
- **THEN** 调用分配接口
- **AND** 未配置时跳过

#### Scenario: 上游错误

- **WHEN** Chatwoot 返回 5xx/429
- **THEN** 返回可重试错误
- **AND** 由同步任务退避重试
