# Spec Delta

## MODIFIED Requirements

### Requirement: T0–T3 判定与降级

系统 MUST 要求 T2 及以上才能访问受保护数据，T1 只允许低敏只读；每次受保护工具调用 MUST 重新读取当前有效等级。任何验证失败 MUST 立即降级，等级 MUST NOT 因缓存而升高。T3 MUST 在 T2 基础上要求有效的二次认证授权窗口。

#### Scenario: T0 访问受保护数据

- **WHEN** 无有效链接的客户请求 T2 工具
- **THEN** 返回 403 `IDENTITY_INSUFFICIENT`
- **AND** 不发起工具请求

#### Scenario: T2 访问本人资源

- **WHEN** 有效 T2 链接且目标资源在凭证声明的范围内
- **THEN** 允许继续执行校验链

#### Scenario: 验证失败降级

- **WHEN** 原 T2 链接因凭证过期或撤销失效
- **THEN** 下一次判定立即按 T1/T0 处理
- **AND** 不使用历史缓存等级

#### Scenario: 需要 T3

- **WHEN** 工具要求 T3 且没有有效二次认证授权
- **THEN** 返回 403 `IDENTITY_INSUFFICIENT`
- **AND** 可创建 OTP 挑战

#### Scenario: T3 授权有效

- **WHEN** 工具要求 T3 且存在有效的二次认证授权
- **THEN** 允许继续执行校验链
- **AND** 授权窗口结束后自动失效

## ADDED Requirements

### Requirement: T3 OTP 挑战

系统 SHALL 为 T3 操作创建一次性 OTP 挑战，验证码 MUST 只以哈希形式保存，默认有效期 5 分钟、最多尝试 3 次；通知 MUST 通过可插拔通知器发送，任何日志与响应 MUST NOT 包含验证码。

#### Scenario: 创建挑战

- **WHEN** 需要 T3 且当前客户具备有效 T2 链接
- **THEN** 创建挑战并返回挑战标识与过期时间
- **AND** 通过通知器发送验证码

#### Scenario: 无 T2 基础

- **WHEN** 当前客户没有有效 T2 链接
- **THEN** 拒绝创建 T3 挑战
- **AND** 返回 `IDENTITY_INSUFFICIENT`

#### Scenario: 记录不含验证码

- **WHEN** 挑战创建或校验
- **THEN** 日志与审计不含验证码
- **AND** 数据库只存哈希与盐

### Requirement: T3 校验与授权窗口

系统 SHALL 提供 T3 校验接口；校验成功 MUST 生成短期授权窗口（默认 5 分钟），在该窗口内允许该客户的 T3 工具调用。错误、过期或尝试次数超限 MUST 返回 `IDENTITY_INSUFFICIENT` 并使挑战失效。

#### Scenario: 校验成功

- **WHEN** 客户提交正确验证码且挑战未过期
- **THEN** 生成授权窗口
- **AND** T3 工具在窗口内可执行

#### Scenario: 错误验证码

- **WHEN** 提交错误验证码
- **THEN** 增加尝试计数并返回 `IDENTITY_INSUFFICIENT`
- **AND** 达到上限后挑战失效

#### Scenario: 窗口过期

- **WHEN** 授权窗口超过有效期
- **THEN** 下一次 T3 判定要求新的挑战
- **AND** 不自动续期

#### Scenario: 链接失效

- **WHEN** 客户身份链接被撤销或过期
- **THEN** 已签发的 T3 授权同时失效
- **AND** 后续判定按当前等级处理
