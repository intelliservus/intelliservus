# Spec Delta

## ADDED Requirements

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
