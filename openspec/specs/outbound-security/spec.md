# outbound-security Specification

## Purpose

定义平台所有主动出站访问的统一入口：目标分档、地址校验与 DNS 绑定、跳转与限额、凭证边界和审计，确保 SSRF、DNS 重绑定与凭证外泄在任何调用方都无法绕过。

## Requirements

### Requirement: 统一出站入口

系统 MUST 让所有主动出站访问（知识抓取、工具执行、JWKS、Chatwoot、模型与 embedding 供应商）经同一出站组件发起；业务模块 MUST NOT 直接实例化 HTTP 客户端，且该约束 MUST 由自动化测试阻断回归。

#### Scenario: 业务模块尝试直连

- **WHEN** 除出站模块外的源码实例化 HTTP 客户端
- **THEN** 架构测试失败
- **AND** CI 阻止合并

#### Scenario: 调用方经端口发起

- **WHEN** 任一模块需要访问外部或平台端点
- **THEN** 通过出站端口提交请求并获得统一响应
- **AND** 该次尝试写入出站审计

### Requirement: 目标分档

系统 MUST 区分两类目标：租户可控 URL MUST 使用 `tenant` 档，仅允许 http/https、端口 80/443 与公网地址；平台管理员静态配置的端点 MAY 使用 `platform` 档，允许私网与任意端口。档位 MUST 由调用点固定，MUST NOT 由请求参数选择。

#### Scenario: 租户 URL 指向私网

- **WHEN** `tenant` 档目标解析到回环、私网、链路本地或保留地址
- **THEN** 拒绝请求并返回 `OUTBOUND_BLOCKED`
- **AND** 不建立连接

#### Scenario: 平台配置私网端点

- **WHEN** `platform` 档访问管理员配置的私网 Chatwoot 或自托管模型端点
- **THEN** 允许连接
- **AND** 仍执行 DNS 绑定、跳转复验与审计

#### Scenario: 平台档指向元数据

- **WHEN** `platform` 档目标指向云元数据或链路本地地址
- **THEN** 仍然拒绝
- **AND** 记录拦截原因

#### Scenario: 请求试图切换档位

- **WHEN** 调用方通过请求字段要求放宽档位
- **THEN** 系统忽略该字段
- **AND** 使用调用点固定的档位

### Requirement: 地址规范化与 IP 校验

系统 MUST 在连接前规范化主机（IDNA）并拒绝 userinfo、fragment 与 IPv6 zone id；整数、十六进制、八进制形式的 IP MUST 按解析后的实际地址校验；IPv4-mapped IPv6 MUST 还原为 IPv4 校验；私网判定 MUST 包含 `100.64.0.0/10` 与已知云元数据地址。

#### Scenario: 编码形式的回环地址

- **WHEN** 目标写作整数、十六进制或八进制形式并解析为回环地址
- **THEN** 拒绝连接
- **AND** 返回 `OUTBOUND_BLOCKED`

#### Scenario: 混合地址形式

- **WHEN** 目标使用 IPv4-mapped IPv6 指向私网
- **THEN** 按 IPv4 私网规则拒绝

#### Scenario: 非法主机形态

- **WHEN** URL 含 userinfo、fragment 或 zone id
- **THEN** 拒绝请求
- **AND** 不发起 DNS 解析

### Requirement: DNS 绑定与重绑定防护

系统 MUST 每次跳转只解析一次，校验全部解析结果后选择公网地址连接，并设置 `Host` 与 SNI；连接 MUST 使用已校验 IP，MUST NOT 二次解析。同一次解析同时返回公网与私网地址时 MUST 按 DNS 重绑定拒绝。

#### Scenario: 解析结果变化无效

- **WHEN** 连接建立前 DNS 答案发生变化
- **THEN** 系统仍连接已校验 IP
- **AND** 不发起第二次解析

#### Scenario: 混合解析

- **WHEN** 同一次解析同时包含公网与私网地址
- **THEN** 返回 `OUTBOUND_DNS_REBIND_DETECTED`
- **AND** 不建立连接

#### Scenario: 全部私网

- **WHEN** 解析结果全部为私网地址
- **THEN** 返回 `OUTBOUND_BLOCKED`
- **AND** 记录解析 IP

### Requirement: 跳转控制

系统 MUST 手动处理 301/302/303/307/308，每次跳转重新执行完整校验，最多 5 次；MUST NOT 跟随跨 scheme 跳转；303 与非 GET/HEAD 的 301/302 MUST 改为 GET 且丢弃请求体。

#### Scenario: 超过跳转上限

- **WHEN** 跳转超过 5 次
- **THEN** 终止请求并返回 `OUTBOUND_BLOCKED`
- **AND** 审计记录完整跳转链

#### Scenario: 跨 scheme 跳转

- **WHEN** 跳转目标改变 scheme
- **THEN** 拒绝跟随
- **AND** 不发起新连接

#### Scenario: 跳转到内网

- **WHEN** 跳转目标解析到私网或元数据地址
- **THEN** 拒绝并记录该跳的解析结果

### Requirement: 并发与 QPS 限额

系统 SHALL 按 `(tenant_id, 目标 host)` 在进程内限制并发与 QPS（默认并发 8、QPS 20、burst 20）；超限 MUST 以可重试错误返回并写审计，MUST NOT 排队到超时。

#### Scenario: 并发超限

- **WHEN** 同一租户对同一目标的在途请求超过并发上限
- **THEN** 新请求快速失败并标记可重试
- **AND** 不建立连接

#### Scenario: QPS 超限

- **WHEN** 短时间请求超过令牌桶速率
- **THEN** 返回可重试错误
- **AND** 审计记录限流原因

### Requirement: 凭证与会话边界

出站组件 MUST NOT 自动附加 Cookie、平台凭证或来源信息；MUST 忽略环境代理（`trust_env=false`）；只有调用方显式提供的头会被发送，且凭证类头 MUST 仅由持有凭证的模块按目标域名决定。

#### Scenario: 环境代理

- **WHEN** 运行环境设置了 HTTP(S)_PROXY
- **THEN** 出站请求仍直连已校验 IP
- **AND** 不经由环境代理

#### Scenario: 抓取外部网页

- **WHEN** 知识抓取访问租户 URL
- **THEN** 请求不包含平台 Cookie 或内部凭证

#### Scenario: 工具凭证

- **WHEN** 工具执行附加凭证
- **THEN** 仅当目标域名与凭证声明的域名一致时才发送
- **AND** 凭证不出现在日志与审计中

### Requirement: 出站审计

系统 MUST 为每次尝试（允许或拦截）写一条追加审计，包含模块、租户/工作空间、可选 run/执行、档位、脱敏 URL、目标 host、解析 IP、跳转链、判定、状态、耗时与拦截原因；MUST NOT 记录请求/响应体、凭证或完整查询值。

#### Scenario: 拦截也留痕

- **WHEN** 请求因地址、跳转或限额被拦截
- **THEN** 写入 `decision=blocked` 的审计
- **AND** 包含拦截原因与已解析地址

#### Scenario: 审计写失败

- **WHEN** 审计写入失败
- **THEN** 业务判定不变
- **AND** 记录告警日志

### Requirement: 失败语义

系统 SHALL 将超时、响应过大、地址/跳转拦截与传输失败映射为稳定错误码；超时 MUST 保留 `TOOL_TIMEOUT_UNKNOWN` 语义，工具调用不得因出站超时被自动重试。

#### Scenario: 响应过大

- **WHEN** 响应体超过调用方上限或全局上限
- **THEN** 终止读取并返回 `OUTBOUND_SIZE_EXCEEDED`
- **AND** 不返回部分响应体

#### Scenario: 超时

- **WHEN** 连接或读取超过调用方超时
- **THEN** 返回超时错误
- **AND** 工具执行按未知结果处理且不自动重试
