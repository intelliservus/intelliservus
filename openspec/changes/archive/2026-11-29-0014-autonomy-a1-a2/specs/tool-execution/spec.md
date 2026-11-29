# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
