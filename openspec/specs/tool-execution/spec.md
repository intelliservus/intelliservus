# tool-execution Specification

## Purpose

定义 Agent 可调用的受控工具：如何以不可变版本声明工具、如何绑定到 Agent 版本、如何在固定校验链与风险矩阵下执行、如何保证幂等与处理未知结果，以及执行结果如何脱敏后返回并留痕。本能力不定义客户身份，也不负责统一出站连接器的完整实现。

## Requirements

### Requirement: 工具定义与不可变版本

系统 SHALL 以工作空间为边界管理工具，并把每次版本化冻结为不可修改的 ToolVersion 快照，快照包含方法、目标地址模板、参数与响应 Schema、风险等级、超时、重试策略与 `checksum`。工具名称在同一 Workspace 内 MUST 唯一。

#### Scenario: 创建工具

- **WHEN** 管理员在工作空间内创建工具并提供名称、方法与地址模板
- **THEN** 返回 201 与工具标识
- **AND** 工具初始为草稿状态

#### Scenario: 名称重复

- **WHEN** 同一 Workspace 内创建同名工具
- **THEN** 返回 409 `RESOURCE_CONFLICT`

#### Scenario: 创建版本

- **WHEN** 调用者为工具创建版本
- **THEN** 生成递增的 `version_no`、规范化快照与 `checksum`
- **AND** 版本创建后不可修改或删除

#### Scenario: 版本参数缺失

- **WHEN** 工具版本缺少地址模板、参数 Schema 或风险等级
- **THEN** 返回 400 `PARAM_INVALID` 或 422 `SCHEMA_VALIDATION_FAILED`
- **AND** 不创建版本

### Requirement: 目标地址受控

系统 MUST 只从 ToolVersion 的静态地址或受控模板变量构造请求地址；模型提供的参数 MUST NOT 成为 URL 的主机、端口或 scheme。模板变量只允许进入路径与查询串，且 MUST 按 Schema 校验。

#### Scenario: 模型尝试指定主机

- **WHEN** 模型在参数中提供完整 URL 或主机名
- **THEN** 执行被拒绝并返回 400 `PARAM_INVALID`
- **AND** 不发起网络请求

#### Scenario: 受控模板变量

- **WHEN** 地址模板含路径变量且参数通过 Schema 校验
- **THEN** 变量被编码后代入路径或查询串
- **AND** 主机与 scheme 保持 ToolVersion 中的值

### Requirement: Agent 工具绑定

系统 SHALL 把 ToolVersion 绑定到 AgentVersion，并记录作用域与工具版本的风险等级。执行 MUST 只接受当前 AgentVersion 快照中绑定的 ToolVersion。

#### Scenario: 绑定并执行

- **WHEN** AgentVersion 绑定了某 ToolVersion，运行中请求执行该版本
- **THEN** 绑定校验通过
- **AND** 执行记录引用该 AgentVersion

#### Scenario: 未绑定版本

- **WHEN** 请求执行未绑定到当前 AgentVersion 的工具版本
- **THEN** 返回 403 `TOOL_NOT_BOUND`
- **AND** 不发起网络请求

#### Scenario: 绑定记录风险

- **WHEN** 绑定的工具版本风险等级为 R1
- **THEN** 绑定记录该等级
- **AND** 后续执行以绑定的等级参与风险判定

### Requirement: 凭证引用式存储

系统 MUST 以信封加密保存工具凭证，数据库只存密文与引用；任何 API MUST NOT 回传明文，只返回掩码与最后使用时间。凭证 MUST 支持轮换与立即吊销，解密只发生在执行瞬间且不写入日志。

#### Scenario: 保存凭证

- **WHEN** 管理员为工具提交凭证
- **THEN** 凭证加密后保存并返回掩码
- **AND** 响应中不含明文

#### Scenario: 已吊销凭证

- **WHEN** 使用已吊销的凭证执行工具
- **THEN** 执行被拒绝
- **AND** 不发起携带该凭证的请求

#### Scenario: 轮换双活

- **WHEN** 凭证处于新旧双活窗口
- **THEN** 新凭证用于新请求
- **AND** 旧凭证在窗口内仍可完成在途请求

### Requirement: 固定校验链

系统 MUST 按 §9.2 的固定顺序执行十步校验，任一步失败即终止并返回该步的错误码：工具存在且启用、绑定到当前 AgentVersion、租户/工作空间拥有、客户身份等级足够、目标资源归属当前客户、风险与自治相容、确认/审批已满足、参数通过 Schema、出站目标安全、幂等键可用。校验失败 MUST 落 ToolExecution 与审计。

#### Scenario: 工具被停用

- **WHEN** 请求执行已停用或不存在的工具
- **THEN** 返回 404 `TOOL_NOT_FOUND`
- **AND** 不执行后续校验

#### Scenario: 跨租户工具

- **WHEN** 请求执行其他租户的工具版本
- **THEN** 返回 404 `TOOL_NOT_FOUND`
- **AND** 响应不泄露该工具是否存在

#### Scenario: 同租户其他工作空间

- **WHEN** 请求执行同一租户下其他工作空间的工具版本
- **THEN** 返回 403 `TOOL_SCOPE_DENIED`
- **AND** 不发起网络请求

#### Scenario: 参数不合 Schema

- **WHEN** 参数缺少必填字段或类型不符
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不发起网络请求

#### Scenario: 校验顺序

- **WHEN** 同时存在多个校验失败条件
- **THEN** 返回顺序最靠前的失败码
- **AND** 记录已执行的校验步骤

### Requirement: 风险矩阵与确认缺口

系统 SHALL 按 R0–R3 × A0–A2 矩阵判定是否允许执行；工具可配置比矩阵更严格的策略。A0 下 R2 只记录执行计划或 Mock 结果、R3 禁止；A1 下 R2/R3 MUST 先创建待审批记录并以 `CONFIRMATION_REQUIRED` 阻断，批准后才执行；A2 下 R2 允许执行、R3 默认禁止。

#### Scenario: A0 只读工具

- **WHEN** A0 Run 调用 R0 或 R1 工具
- **THEN** 允许执行
- **AND** 结果作为只读数据返回

#### Scenario: A0 写工具

- **WHEN** A0 Run 调用 R2 工具
- **THEN** 不发起网络请求
- **AND** 记录计划或 Mock 结果

#### Scenario: 高风险工具

- **WHEN** A0 或 A2 调用 R3 工具
- **THEN** 返回 403 `RISK_NOT_ALLOWED`
- **AND** 写入拒绝审计

#### Scenario: 需要确认

- **WHEN** A1 调用 R2 或 R3 工具且不存在有效批准
- **THEN** 返回 409 `CONFIRMATION_REQUIRED`
- **AND** 执行记录置为 `NEEDS_CONFIRMATION`
- **AND** 不发起网络请求

### Requirement: 幂等键与安全重放

系统 MUST 以 `sha256(tenant_id | workspace_id | tool_version_id | business_action_ref | canonical(params))` 计算幂等键，并以 `(tool_version_id, idempotency_key)` 唯一约束保证真实副作用只发生一次。上游支持幂等时 MUST 透传 `Idempotency-Key`；同一键重复请求 MUST 返回已有结果或明确的冲突，不得再次执行。

#### Scenario: 重复请求

- **WHEN** 同一幂等键再次请求执行
- **THEN** 不发起新的网络请求
- **AND** 返回既有执行记录的结果或 `IDEMPOTENCY_CONFLICT`

#### Scenario: 并发重复请求

- **WHEN** 两个相同幂等键的请求同时到达
- **THEN** 只有一个进入执行
- **AND** 另一个等待或返回既有结果

#### Scenario: 不同业务动作

- **WHEN** 同一工具、同一参数但 `business_action_ref` 不同
- **THEN** 生成不同幂等键
- **AND** 允许各自执行一次

### Requirement: 未知结果进入核查

系统 MUST 在请求超时且远端结果未知时把执行置为 `TIMEOUT_UNKNOWN`，MUST NOT 自动重试，并列入人工核查队列；核查结论 MUST 写回该执行记录。对不提供状态查询能力的上游，该业务动作标记为不可自动重试。

#### Scenario: 请求超时

- **WHEN** 工具请求超时且无法确认远端是否已执行
- **THEN** 状态为 `TIMEOUT_UNKNOWN`
- **AND** 不自动重试

#### Scenario: 核查结论

- **WHEN** 人工核查确认远端已执行或未执行
- **THEN** 结论写回执行记录
- **AND** 后续同键请求按结论处理

#### Scenario: 支持状态查询

- **WHEN** 上游提供状态查询能力且幂等键已占用
- **THEN** 先查询业务状态再决定是否重放
- **AND** 查询本身不产生副作用

### Requirement: 受控结果返回

系统 SHALL 在执行后校验响应 Schema，并按字段白名单脱敏后返回摘要；响应不符合 Schema 时 MUST 按失败处理，MUST NOT 返回部分数据。ToolExecution MUST 记录输入摘要、输出摘要、状态、幂等键、耗时与拒绝原因。

#### Scenario: 响应不符合 Schema

- **WHEN** 上游返回的响应缺少必填字段或类型不符
- **THEN** 执行置为 `FAILED`
- **AND** 不返回部分数据

#### Scenario: 敏感字段脱敏

- **WHEN** 响应包含凭证、令牌或白名单外的字段
- **THEN** 这些字段不出现在返回结果与执行记录中
- **AND** 执行记录保留字段级摘要

#### Scenario: 记录执行

- **WHEN** 任意执行结束
- **THEN** 可读到状态、幂等键、耗时与脱敏后的输入输出摘要
- **AND** `DENIED` 与 `FAILED` 均写入审计

### Requirement: 出站目标检查

系统 MUST 在发起请求前校验出站目标：仅允许 http/https；解析结果 MUST 全部校验并拒绝 loopback、私有网段、链路本地、组播、保留地址与云元数据；连接 MUST 绑定已校验 IP 且禁止二次解析；每次跳转 MUST 重新完整校验，上限 5 次；超时 15s、响应体 ≤5MB。拦截 MUST 记录发起模块、租户/工作空间、脱敏 URL、解析 IP、跳转链与原因。

#### Scenario: 私网目标

- **WHEN** 目标解析到回环、私有或链路本地地址
- **THEN** 返回 403 `OUTBOUND_BLOCKED`
- **AND** 不建立连接

#### Scenario: 云元数据地址

- **WHEN** 目标指向云元数据地址（如 169.254.169.254）
- **THEN** 返回 403 `OUTBOUND_BLOCKED`
- **AND** 写入出站审计

#### Scenario: DNS 重绑定

- **WHEN** 校验后 DNS 解析结果发生变化
- **THEN** 拒绝连接
- **AND** 记录 `OUTBOUND_DNS_REBIND_DETECTED`

#### Scenario: 跳转与限额

- **WHEN** 跳转超过 5 次、超时 15s 或响应体超过 5MB
- **THEN** 终止请求并记录原因
- **AND** 不返回部分响应体

### Requirement: 工具测试

系统 SHALL 提供 `POST /tools/{id}/test`，仅对已创建版本执行一次带标记的测试调用；测试 MUST 走完整校验链与出站检查，MUST NOT 使用业务幂等键，也 MUST NOT 被 Agent Run 引用。

#### Scenario: 测试成功

- **WHEN** 管理员用合法参数测试一个启用版本
- **THEN** 返回脱敏后的响应摘要
- **AND** 执行记录标记为测试来源

#### Scenario: 测试被出站拦截

- **WHEN** 测试目标未通过出站检查
- **THEN** 返回 403 `OUTBOUND_BLOCKED`
- **AND** 不发起网络请求

### Requirement: 授权与隔离

工具管理端点 MUST 校验 `tool:read` 或 `tool:manage`；执行 MUST 只由运行时以服务身份发起，MUST NOT 暴露给终端用户。跨租户或跨工作空间访问 MUST 拒绝，凭证与执行记录 MUST 带租户与工作空间条件读写。

#### Scenario: 缺少权限

- **WHEN** 调用者没有对应权限点
- **THEN** 返回 403 `AUTH_FORBIDDEN`
- **AND** 写入 `decision = deny` 的审计记录

#### Scenario: 跨租户访问

- **WHEN** 调用者访问其他租户的工具、凭证或执行记录
- **THEN** 返回 404 或 403
- **AND** 响应不泄露资源是否存在

### Requirement: 校验链接入客户身份

系统 MUST 用真实客户身份服务替换保守占位，实现 §9.2 第 4/5 步：第 4 步按当前会话联系人的有效绑定判定 T0–T3，第 5 步按企业凭证的 `resources` claim 判定目标资源归属。身份或归属不足 MUST 返回 `IDENTITY_INSUFFICIENT` / `RESOURCE_NOT_OWNED`，且不发起网络请求。

#### Scenario: 无身份绑定

- **WHEN** 工具要求 T2 而当前会话没有有效身份链接
- **THEN** 返回 403 `IDENTITY_INSUFFICIENT`
- **AND** 不发起工具请求

#### Scenario: 等级足够

- **WHEN** 当前会话存在有效 T2 链接且工具要求 T2 或更低
- **THEN** 第 4 步通过
- **AND** 继续校验资源归属

#### Scenario: 资源不属于客户

- **WHEN** 目标资源不在凭证 `resources` 中
- **THEN** 返回 403 `RESOURCE_NOT_OWNED`
- **AND** 不发起工具请求

#### Scenario: 需要 T3

- **WHEN** 工具要求 T3
- **THEN** 返回 403 `IDENTITY_INSUFFICIENT`
- **AND** 由 `0014` 接入二次认证后再放开

#### Scenario: 按会话解析身份

- **WHEN** 执行请求携带会话标识但未直接提供客户标识
- **THEN** 系统按会话联系人解析当前客户身份
- **AND** 不接受调用方伪造的 `customer_id`

### Requirement: 工具资源参数

系统 SHALL 在 ToolVersion 中声明 `resource_param`（请求参数中代表目标资源的字段名）；当 `ownership_required` 为真时 MUST 声明且该字段 MUST 出现在请求 Schema 中，否则拒绝创建版本。执行时系统 MUST 从该字段取值作为资源标识。

#### Scenario: 声明资源参数

- **WHEN** 创建要求归属校验且声明 `resource_param=order_id` 的工具版本
- **THEN** 版本创建成功
- **AND** 执行时以参数 `order_id` 作为资源标识

#### Scenario: 缺少资源参数

- **WHEN** `ownership_required` 为真但未声明 `resource_param`
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不创建版本

#### Scenario: 字段不在 Schema 中

- **WHEN** `resource_param` 指向请求 Schema 中不存在的字段
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不创建版本

#### Scenario: 参数缺失

- **WHEN** 执行时请求参数没有资源字段的值
- **THEN** 返回 403 `RESOURCE_NOT_OWNED`
- **AND** 不发起工具请求

### Requirement: 工具审批

系统 SHALL 为 `NEEDS_CONFIRMATION` 的执行创建审批请求，记录请求人/时间、执行标识、风险等级与过期时间（默认 30 分钟）；审批 MUST 校验 `tool:approve` 权限并写审计。

#### Scenario: 创建审批请求

- **WHEN** A1 下 R2/R3 工具通过前置校验但需要确认
- **THEN** 创建待审批请求
- **AND** 返回执行标识与 `CONFIRMATION_REQUIRED`

#### Scenario: 批准

- **WHEN** 有权限的操作者批准审批
- **THEN** 执行恢复并继续发送请求
- **AND** 审计记录操作者与决定

#### Scenario: 拒绝

- **WHEN** 操作者拒绝审批
- **THEN** 执行置为 `DENIED`
- **AND** 不发起网络请求

#### Scenario: 审批过期

- **WHEN** 审批超过过期时间未处理
- **THEN** 审批失效且执行不可再恢复
- **AND** 后续同键请求按 `CONFIRMATION_REQUIRED` 或冲突处理

### Requirement: 审批后恢复执行

系统 SHALL 在批准后以同一幂等键恢复执行，MUST NOT 生成第二个副作用；恢复前 MUST 重新执行出站检查与参数校验。恢复失败按正常执行失败路径记录。

#### Scenario: 批准后执行一次

- **WHEN** 审批批准后恢复执行
- **THEN** 只发起一次真实请求
- **AND** 执行记录从 `NEEDS_CONFIRMATION` 迁移到终态

#### Scenario: 恢复时出站被拦截

- **WHEN** 恢复时目标地址未通过出站检查
- **THEN** 执行置为 `DENIED`
- **AND** 不发起网络请求

### Requirement: 工具版本历史查询

系统 SHALL 提供 `GET /tools/{id}/versions`，返回工具的全部不可变版本，按 `version_no` 升序。权限 MUST 校验 `tool:read`，跨租户/跨工作空间 MUST 不可见。

#### Scenario: 版本列表

- **WHEN** 有权限用户请求工具版本
- **THEN** 返回版本号、方法、地址模板、风险等级与 checksum

#### Scenario: 工具不存在

- **WHEN** 工具不存在或不在权限范围
- **THEN** 返回 404

### Requirement: 工具执行记录查询

系统 SHALL 提供 `GET /tools/{id}/executions`，按创建时间倒序返回该工具的执行记录。分页 MUST 使用 cursor + limit；SHALL 支持 `state` 过滤。权限 MUST 校验 `tool:read`。

#### Scenario: 执行记录列表

- **WHEN** 有权限用户请求执行记录
- **THEN** 返回状态、幂等键、耗时、拒绝码与脱敏摘要
- **AND** 不返回凭证或完整输入输出

#### Scenario: 按状态过滤

- **WHEN** 请求携带 `state`
- **THEN** 只返回该状态的执行记录

#### Scenario: 翻页

- **WHEN** 请求携带 cursor
- **THEN** 返回下一页且不重复
