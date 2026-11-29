# customer-identity Specification

## Purpose

定义平台如何从渠道联系人建立业务客户身份、如何验证企业 JWS 与 Widget HMAC 凭证、如何判定 T0–T3 等级与资源归属，以及凭证的防重放、撤销与配置管理。本能力只做身份验证与绑定，不签发客户凭证，也不执行二次认证。

## Requirements

### Requirement: 联系人建立

系统 SHALL 在入站消息与联系人事件到达时按 `(channel_id, external_contact_id)` 创建或更新 `support_contacts`，保存上游标识与可更新属性；同一联系人 MUST 只存在一条记录，跨渠道联系人 MUST NOT 自动合并。

#### Scenario: 首次入站消息

- **WHEN** 某渠道收到来自新 `external_contact_id` 的入站消息
- **THEN** 创建联系人记录并关联租户、工作空间与渠道
- **AND** 事件继续正常处理

#### Scenario: 重复联系人

- **WHEN** 同一渠道再次收到同一 `external_contact_id` 的事件
- **THEN** 复用既有联系人并更新可变属性
- **AND** 不创建第二条记录

#### Scenario: 跨渠道不合并

- **WHEN** 同一自然人在两个渠道以不同 `external_contact_id` 出现
- **THEN** 生成两个独立联系人
- **AND** 不做自动合并

### Requirement: 客户身份与绑定

系统 SHALL 以 `(tenant_id, workspace_id, customer_id)` 唯一标识业务客户身份，并通过 `contact_identity_links` 把联系人与身份绑定；链接 MUST 记录来源、验证时间、过期时间与状态。

#### Scenario: 建立绑定

- **WHEN** 企业凭证或 Widget 签名验证通过
- **THEN** 创建或复用对应的客户身份
- **AND** 写入带来源与过期时间的有效链接

#### Scenario: 重复验证

- **WHEN** 同一联系人与同一身份在有效期内再次验证成功
- **THEN** 刷新验证时间与过期时间
- **AND** 不产生重复链接

#### Scenario: 链接过期

- **WHEN** 当前时间超过链接的 `expires_at`
- **THEN** 链接不再参与等级判定
- **AND** 会话身份回落到 T0/T1

### Requirement: 企业凭证验证

系统 MUST 只接受 ES256 签名的 JWS 凭证，并按固定顺序校验：`kid` 对应公钥、签名、`iss` 允许列表、`aud`、`iat`/`exp`（偏差 ±60 秒）、`jti` 未使用、租户与工作空间一致、`auth_level` 覆盖所需等级。任一失败 MUST 返回 `IDENTITY_CREDENTIAL_INVALID` 且不改变现有链接。

#### Scenario: 有效凭证

- **WHEN** 企业提交签名有效、claims 完整且租户匹配的凭证
- **THEN** 建立或刷新 `source=enterprise_sso` 链接
- **AND** 等级为凭证声明的 T1 或 T2

#### Scenario: 过期凭证

- **WHEN** `exp` 早于当前时间减 60 秒
- **THEN** 返回 403 `IDENTITY_CREDENTIAL_INVALID`
- **AND** 不建立链接

#### Scenario: 篡改或错误算法

- **WHEN** 签名字节被修改、算法为 `none` 或其他非 ES256，或 `kid` 无法解析
- **THEN** 返回 403 `IDENTITY_CREDENTIAL_INVALID`
- **AND** 不泄露具体失败细节

#### Scenario: 错误 audience 或 issuer

- **WHEN** `aud` 不是平台受众，或 `iss` 不在该 Workspace 允许列表
- **THEN** 返回 403 `IDENTITY_CREDENTIAL_INVALID`
- **AND** 不发起其他网络请求

#### Scenario: 重放 jti

- **WHEN** 同一 `jti` 再次被提交
- **THEN** 返回 403 `IDENTITY_CREDENTIAL_INVALID`
- **AND** 已有的身份链接不受影响

#### Scenario: 跨租户凭证

- **WHEN** 凭证中的 `tenant_id`/`workspace_id` 与提交目标不一致
- **THEN** 返回 403 `IDENTITY_CREDENTIAL_INVALID`
- **AND** 不泄露目标是否有配置

### Requirement: JWKS 获取与轮换

系统 SHALL 按 Workspace 配置的 JWKS URL 获取公钥，缓存 5 分钟并按 `kid` 选择；遇到未知 `kid` 时 MUST 至多刷新一次且受限频。JWKS 请求 MUST 只允许 https、超时 5 秒、响应 ≤64KB，并经统一出站端口发起。

#### Scenario: 缓存命中

- **WHEN** 5 分钟内使用同一 `kid` 验证
- **THEN** 使用缓存公钥
- **AND** 不重复请求 JWKS

#### Scenario: 密钥轮换

- **WHEN** 凭证携带未缓存的 `kid`
- **THEN** 刷新 JWKS 一次后重试验证
- **AND** 旧 `kid` 在缓存过期前保持可用

#### Scenario: JWKS 不可用

- **WHEN** JWKS 请求超时、被出站检查拦截或返回非 200
- **THEN** 验证失败并返回 `IDENTITY_CREDENTIAL_INVALID`
- **AND** 不降级为跳过签名校验

### Requirement: Widget 身份验证

系统 SHALL 使用渠道的 Widget HMAC 密钥校验 `HMAC-SHA256("{identifier}.{timestamp}", token)`，时间窗 ±300 秒，并拒绝重复 nonce。Widget 验证 MUST 最高只授予 T1；密钥 MUST 信封加密保存且任何 API 不回传明文。

#### Scenario: 有效 Widget 签名

- **WHEN** 签名正确、时间窗有效且 nonce 未使用
- **THEN** 建立 `source=widget_hmac` 的 T1 链接
- **AND** nonce 被记录以防止重放

#### Scenario: 签名错误或超时

- **WHEN** 签名不匹配或时间戳超出 ±300 秒
- **THEN** 返回 403 `IDENTITY_CREDENTIAL_INVALID`
- **AND** 不建立链接

#### Scenario: 未配置密钥

- **WHEN** 渠道没有可用的 Widget 密钥
- **THEN** 返回 403 `IDENTITY_CREDENTIAL_INVALID`
- **AND** 不尝试使用其他渠道的密钥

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

### Requirement: 资源归属判定

系统 MUST 以企业凭证的 `resources` claim 判定资源归属；claim 缺失、资源不在 claim 内或凭证未声明资源时 MUST 返回 `RESOURCE_NOT_OWNED`。判定 MUST NOT 依赖客户可修改的请求字段。

#### Scenario: 资源在范围内

- **WHEN** 目标资源标识包含在有效凭证的 `resources` 中
- **THEN** 归属校验通过

#### Scenario: 资源不在范围

- **WHEN** 目标资源标识不在 `resources` 中
- **THEN** 返回 403 `RESOURCE_NOT_OWNED`
- **AND** 不发起工具请求

#### Scenario: 缺少资源声明

- **WHEN** 凭证没有 `resources` claim 而工具要求归属校验
- **THEN** 返回 403 `RESOURCE_NOT_OWNED`
- **AND** 不按"默认放行"处理

### Requirement: 撤销与生命周期

系统 SHALL 支持管理员吊销链接与企业撤销回调；吊销 MUST 立即生效且不物理删除记录。企业撤销 MUST 使用同一 issuer 的签名凭证并声明 `event=revoke`。

#### Scenario: 管理员吊销

- **WHEN** 管理员吊销某条身份链接
- **THEN** 链接状态置为 `expired`
- **AND** 写入审计记录

#### Scenario: 企业撤销

- **WHEN** 企业提交签名有效的撤销凭证
- **THEN** 该客户在该 Workspace 的全部链接失效
- **AND** 后续判定回落到 T0/T1

#### Scenario: 撤销后重放

- **WHEN** 已撤销客户使用撤销前签发的企业凭证再次验证
- **THEN** 凭证若仍在有效期内可重新建立链接
- **AND** 企业需通过撤销窗口或缩短有效期控制风险

### Requirement: 身份配置管理

系统 SHALL 允许按 Workspace 配置一个或多个企业 issuer（issuer、JWKS URL、允许算法），并校验 `tool:read`/对应身份管理权限；跨租户访问 MUST 拒绝。

#### Scenario: 配置 issuer

- **WHEN** 管理员为 Workspace 添加 issuer 与 https JWKS URL
- **THEN** 保存配置并用于后续验证

#### Scenario: 非 https JWKS

- **WHEN** JWKS URL 不是 https 或解析到内网地址
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不保存配置

#### Scenario: 跨租户配置

- **WHEN** 调用者读取或修改其他租户的身份配置
- **THEN** 返回 404 或 403
- **AND** 响应不泄露配置是否存在

### Requirement: 验证端点与信息保护

验证端点 MUST 接受 `workspace_id` 与联系人标识，MUST NOT 在日志、响应或审计中记录凭证原文、签名或 HMAC 密钥；错误响应 MUST 使用统一错误码且不区分"配置不存在"与"凭证无效"。

#### Scenario: 响应不含凭证

- **WHEN** 任意验证成功或失败
- **THEN** 响应只包含等级、链接标识与过期时间等最小信息
- **AND** 日志中不出现凭证或签名原文

#### Scenario: 配置不存在

- **WHEN** 提交目标 Workspace 没有身份配置
- **THEN** 返回 403 `IDENTITY_CREDENTIAL_INVALID`
- **AND** 不泄露该 Workspace 是否存在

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
