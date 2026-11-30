# web-console Specification

## ADDED Requirements

### Requirement: 工作空间上下文选择

渠道与 Agent 页面 SHALL 基于明确选择的工作空间工作。平台管理员 MUST 先选择租户，再选择该租户下的工作空间；租户管理员 SHALL 从本租户工作空间中选择。未选择工作空间时 MUST NOT 发起依赖工作空间的请求。

#### Scenario: 平台管理员选择工作空间

- **WHEN** 平台管理员打开渠道或 Agent 页面
- **THEN** 先选择租户
- **AND** 再选择该租户下的工作空间

#### Scenario: 租户管理员选择工作空间

- **WHEN** 租户管理员打开渠道或 Agent 页面
- **THEN** 只看到本租户的工作空间

#### Scenario: 尚未选择工作空间

- **WHEN** 用户尚未选择工作空间
- **THEN** 页面显示选择提示
- **AND** 不发起渠道或 Agent 列表请求

### Requirement: 渠道管理页面

系统 SHALL 展示所选工作空间的 Chatwoot 映射状态与渠道列表，包括映射状态、失败步骤、错误信息，以及渠道显示名、状态与默认 Agent。列表 MUST 直接消费现有数组接口。

#### Scenario: 已有映射

- **WHEN** 工作空间存在 Chatwoot 映射
- **THEN** 页面显示映射状态与开通进度

#### Scenario: 尚未开通映射

- **WHEN** 工作空间没有 Chatwoot 映射
- **THEN** 页面显示未开通提示
- **AND** 仍展示已有渠道

#### Scenario: 列表为空或失败

- **WHEN** 渠道列表为空或请求失败
- **THEN** 分别显示空态或可重试错误

### Requirement: 渠道创建

系统 SHALL 支持 `register`（登记已有 account/inbox）与 `provision`（自动开通）两种方式。`register` MUST 提供 account id 与 inbox id；`provision` MUST 提供 inbox 名称。依赖配置缺失时 MUST 显示依赖错误。

#### Scenario: 登记已有渠道

- **WHEN** 有权限用户提交 account id、inbox id 与显示名
- **THEN** 渠道出现在列表
- **AND** 映射状态被刷新

#### Scenario: 自动开通

- **WHEN** 有权限用户提交 inbox 名称
- **THEN** 系统调用开通流程
- **AND** 页面显示最新映射状态

#### Scenario: 依赖未配置

- **WHEN** 后端返回 503 依赖不可用
- **THEN** 页面显示依赖错误
- **AND** 不把渠道显示为已创建

#### Scenario: 参数错误

- **WHEN** 后端返回 `PARAM_INVALID`
- **THEN** 字段错误显示在对应输入下

### Requirement: 渠道编辑与默认 Agent 绑定

系统 SHALL 允许修改渠道显示名、启用/停用状态，并绑定或解绑默认 Agent。绑定的 Agent MUST 属于同一工作空间且已发布。

#### Scenario: 修改显示名与状态

- **WHEN** 有权限用户保存显示名或状态
- **THEN** 列表显示最新值

#### Scenario: 绑定已发布 Agent

- **WHEN** 用户选择同一工作空间内已发布的 Agent
- **THEN** 渠道保存默认 Agent
- **AND** 列表显示该 Agent

#### Scenario: 绑定非法 Agent

- **WHEN** 后端拒绝未发布或跨工作空间 Agent
- **THEN** 页面显示服务端错误
- **AND** 保留用户选择

### Requirement: Agent 管理页面

系统 SHALL 展示所选工作空间的 Agent 列表（名称、状态、当前版本），并允许创建 Agent。创建 MUST 只要求名称；重复名称 MUST 显示冲突错误。

#### Scenario: Agent 列表

- **WHEN** 用户打开 Agent 页面
- **THEN** 显示 Agent 名称、状态与当前版本

#### Scenario: 创建 Agent

- **WHEN** 有权限用户提交合法名称
- **THEN** 创建成功并出现在列表

#### Scenario: 名称冲突

- **WHEN** 名称已存在
- **THEN** 页面显示冲突错误

### Requirement: Agent 草稿编辑

系统 SHALL 允许编辑 Agent 草稿的指令、SOP、模型参数（provider、name、temperature、max_tokens）、自治等级与接管策略。保存失败 MUST 保留用户输入。

#### Scenario: 保存草稿

- **WHEN** 有权限用户修改并保存草稿
- **THEN** 页面显示最新草稿

#### Scenario: 参数错误

- **WHEN** 后端返回 `PARAM_INVALID`
- **THEN** 错误显示在对应字段下
- **AND** 保留用户输入

### Requirement: Agent 版本与发布

系统 SHALL 展示版本历史，允许把当前草稿冻结为新版本、发布指定版本与回滚到指定版本。未设置指令时创建版本 MUST 失败并提示。

#### Scenario: 创建版本

- **WHEN** 有权限用户点击创建版本
- **THEN** 版本历史出现新版本

#### Scenario: 未设置指令

- **WHEN** 草稿没有指令时创建版本
- **THEN** 页面显示错误
- **AND** 不产生新版本

#### Scenario: 发布与回滚

- **WHEN** 有权限用户选择版本并确认发布或回滚
- **THEN** Agent 的当前版本更新
- **AND** 版本历史标记生效版本

### Requirement: 渠道与 Agent 权限

系统 SHALL 按 `channel:read/manage` 与 `agent:read/manage` 控制操作入口；隐藏入口 MUST NOT 作为授权手段，后端 403 MUST 显示为错误。发布、回滚与绑定类操作 MUST 二次确认。

#### Scenario: 只读用户

- **WHEN** 用户只有读权限
- **THEN** 不显示创建、编辑、发布或绑定入口

#### Scenario: 后端拒绝

- **WHEN** 操作被后端以 403 拒绝
- **THEN** 页面显示无权限错误
- **AND** 不把操作显示为成功

#### Scenario: 发布确认

- **WHEN** 用户触发发布或回滚
- **THEN** 先显示确认对话框
- **AND** 取消时不发请求
