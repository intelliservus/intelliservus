# web-console Specification

## ADDED Requirements

### Requirement: 身份页面工作空间上下文

身份页面 SHALL 基于明确选择的工作空间工作。平台管理员 MUST 先选择租户，再选择该租户下的工作空间；租户管理员 SHALL 从本租户工作空间中选择。未选择工作空间时 MUST NOT 发起身份配置或链接请求。

#### Scenario: 平台管理员选择工作空间

- **WHEN** 平台管理员打开身份页面
- **THEN** 先选择租户
- **AND** 再选择该租户下的工作空间

#### Scenario: 租户管理员选择工作空间

- **WHEN** 租户管理员打开身份页面
- **THEN** 只看到本租户的工作空间

#### Scenario: 尚未选择工作空间

- **WHEN** 用户尚未选择工作空间
- **THEN** 显示选择提示
- **AND** 不发起身份相关请求

### Requirement: 身份配置查看与编辑

系统 SHALL 展示工作空间的企业 issuer 列表（issuer、JWKS URL、算法 ES256），并允许有权限用户新增、删除 issuer 后整体保存。保存 MUST 使用 `PUT /workspaces/{id}/identity-config`；未出现在提交列表中的既有 issuer MUST 被停用。

#### Scenario: 查看配置

- **WHEN** 用户选择工作空间
- **THEN** 显示当前 issuer 列表与 Widget 密钥状态

#### Scenario: 新增 issuer

- **WHEN** 有权限用户添加 issuer 与 JWKS URL 并保存
- **THEN** 保存成功后列表显示新 issuer

#### Scenario: 删除 issuer

- **WHEN** 有权限用户移除某 issuer 并保存
- **THEN** 保存成功后列表不再显示该 issuer

#### Scenario: 非法 JWKS URL

- **WHEN** 后端拒绝非法 JWKS URL
- **THEN** 页面显示可读错误
- **AND** 保留用户输入

### Requirement: Widget 密钥状态与写入

系统 SHALL 展示各渠道 Widget 密钥的“已配置/未配置”状态。有权限用户 MUST 能为指定渠道写入或轮换密钥；密钥 MUST NOT 回显，页面 MUST NOT 展示明文。

#### Scenario: 密钥状态

- **WHEN** 用户查看身份配置
- **THEN** 每个渠道显示已配置或未配置

#### Scenario: 写入密钥

- **WHEN** 有权限用户为渠道提交新密钥并保存
- **THEN** 页面显示该渠道已配置
- **AND** 不显示密钥明文

#### Scenario: 不写入空密钥

- **WHEN** 用户未填写某渠道的密钥
- **THEN** 保存时不为该渠道提交密钥
- **AND** 不改动其现有配置

#### Scenario: 依赖不可用

- **WHEN** 后端返回 503 密钥存储不可用
- **THEN** 页面显示依赖错误
- **AND** 不把保存显示为成功

### Requirement: 身份链接列表与吊销

系统 SHALL 展示工作空间的身份链接，包括联系人、来源、状态与过期时间。有权限用户 MUST 能吊销链接；吊销 MUST 二次确认，成功后 MUST 刷新列表。

#### Scenario: 链接列表

- **WHEN** 用户选择工作空间
- **THEN** 显示身份链接、来源、状态与过期时间

#### Scenario: 吊销成功

- **WHEN** 有权限用户确认吊销
- **THEN** 调用吊销接口
- **AND** 列表显示该链接已吊销或移除

#### Scenario: 吊销取消

- **WHEN** 用户关闭确认对话框
- **THEN** 不发起吊销请求

#### Scenario: 空列表

- **WHEN** 工作空间没有身份链接
- **THEN** 显示空态

### Requirement: 身份页面权限与错误

系统 SHALL 按 `identity:read/manage` 控制操作入口；隐藏入口 MUST NOT 作为授权手段，后端 403 MUST 显示为错误。页面 MUST 在请求失败时显示可重试错误。

#### Scenario: 只读用户

- **WHEN** 用户只有 `identity:read`
- **THEN** 不显示保存配置或吊销链接入口

#### Scenario: 后端拒绝

- **WHEN** 操作被后端以 403 拒绝
- **THEN** 页面显示无权限错误
- **AND** 不把操作显示为成功

#### Scenario: 加载失败

- **WHEN** 身份配置或链接加载失败
- **THEN** 显示可重试错误
