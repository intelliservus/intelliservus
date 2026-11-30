# web-console Specification

## ADDED Requirements

### Requirement: 模型供应商管理页面

系统 SHALL 为平台管理员展示模型供应商列表，并允许创建供应商（名称、类型、base URL、API key）。列表 MUST 只显示掩码，任何 API 响应 MUST NOT 展示明文密钥；名称冲突 MUST 显示冲突错误。

#### Scenario: 供应商列表

- **WHEN** 平台管理员打开模型页面
- **THEN** 显示供应商名称、类型、base URL、掩码与状态

#### Scenario: 创建供应商

- **WHEN** 平台管理员提交合法供应商信息
- **THEN** 供应商出现在列表
- **AND** 页面不显示明文 API key

#### Scenario: 名称冲突

- **WHEN** 供应商名称已存在
- **THEN** 页面显示冲突错误

#### Scenario: 非平台管理员

- **WHEN** 租户用户访问模型页面
- **THEN** 不渲染业务内容
- **AND** 不发起越权请求

### Requirement: 模型配置管理页面

系统 SHALL 展示模型配置列表，并允许平台管理员基于启用中的供应商创建配置（名称、供应商、模型名、temperature、max tokens）。

#### Scenario: 配置列表

- **WHEN** 平台管理员打开模型页面
- **THEN** 显示配置名称、供应商、模型名与参数

#### Scenario: 创建配置

- **WHEN** 平台管理员选择启用供应商并提交合法参数
- **THEN** 配置出现在列表

#### Scenario: 非法供应商

- **WHEN** 后端拒绝不存在或停用的供应商
- **THEN** 页面显示服务端错误
- **AND** 保留用户输入

### Requirement: Run 查询与详情

系统 SHALL 允许按 Run ID 查询 Run 详情。详情 MUST 显示状态、Agent 版本、模型、token 用量、Trace ID 与错误码（如有）；查询不存在或跨租户 Run MUST 显示未找到。

#### Scenario: 查询成功

- **WHEN** 用户输入存在的 Run ID
- **THEN** 页面显示 Run 详情

#### Scenario: 未找到

- **WHEN** Run 不存在或不在权限范围
- **THEN** 页面显示未找到错误

### Requirement: Run 全链路 Trace

系统 SHALL 展示 Run 的 Trace 分段：Webhook、消息、处理记录、会话、Run、模型调用、检索、工具执行与发送。缺失分段 MUST 显示为空，不报错。

#### Scenario: 完整链路

- **WHEN** 用户查看有完整 Trace 的 Run
- **THEN** 页面显示各分段标识与摘要

#### Scenario: 缺失分段

- **WHEN** Trace 缺少某一段
- **THEN** 该段显示为空或“无记录”
- **AND** 页面仍正常显示其他段

### Requirement: Run 取消

系统 SHALL 允许有权限用户取消 `queued` 或 `running` 的 Run。取消 MUST 二次确认；取消成功后 MUST 刷新 Run 状态，终态 Run MUST NOT 显示取消入口。

#### Scenario: 取消成功

- **WHEN** 有权限用户确认取消在途 Run
- **THEN** 调用取消接口
- **AND** Run 状态刷新

#### Scenario: 取消取消

- **WHEN** 用户关闭确认对话框
- **THEN** 不发起取消请求

#### Scenario: 终态 Run

- **WHEN** Run 已成功、失败或取消
- **THEN** 不显示取消入口

### Requirement: 模型与运行权限

系统 SHALL 按 `model:read/manage`、`run:read/run:cancel` 控制操作入口；隐藏入口 MUST NOT 作为授权手段，后端 403 MUST 显示为错误。

#### Scenario: 只读用户

- **WHEN** 用户只有读权限
- **THEN** 不显示创建供应商/配置或取消 Run 的入口

#### Scenario: 后端拒绝

- **WHEN** 操作被后端以 403 拒绝
- **THEN** 页面显示无权限错误
- **AND** 不把操作显示为成功
