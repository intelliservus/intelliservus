# web-console Specification

## ADDED Requirements

### Requirement: 知识库列表与创建

系统 SHALL 在所选工作空间展示知识库列表，并允许有权限用户创建知识库。列表为空或请求失败时 MUST 显示空态或可重试错误；名称冲突 MUST 显示冲突错误。

#### Scenario: 知识库列表

- **WHEN** 用户选择工作空间
- **THEN** 显示该工作空间的知识库

#### Scenario: 创建知识库

- **WHEN** 有权限用户提交合法名称
- **THEN** 知识库出现在列表

#### Scenario: 名称冲突

- **WHEN** 名称已存在
- **THEN** 页面显示冲突错误

### Requirement: 文档摄取

系统 SHALL 支持通过文件或 URL 向知识库摄取文档。文件上传 MUST 使用 `multipart/form-data`；URL 摄取 MUST 提交 URL 与可选名称；摄取成功 MUST 刷新文档列表。

#### Scenario: 上传文件

- **WHEN** 有权限用户选择文件并提交
- **THEN** 返回文档与摄取任务
- **AND** 文档出现在列表

#### Scenario: URL 摄取

- **WHEN** 有权限用户提交合法 URL
- **THEN** 返回文档与摄取任务
- **AND** 文档出现在列表

#### Scenario: 摄取参数错误

- **WHEN** 后端返回 `PARAM_INVALID`
- **THEN** 页面显示可读错误
- **AND** 不把文档显示为已摄取

### Requirement: 文档版本查看

系统 SHALL 允许查看文档的版本历史，包括版本号、状态、checksum 与创建时间。

#### Scenario: 查看版本

- **WHEN** 用户点击文档的版本入口
- **THEN** 显示该文档的版本列表

#### Scenario: 版本为空

- **WHEN** 文档尚无版本
- **THEN** 显示空态

### Requirement: 知识库发布

系统 SHALL 允许有权限用户发布知识库快照。发布 MUST 二次确认；成功后 MUST 显示新发布的版本信息。

#### Scenario: 发布成功

- **WHEN** 有权限用户确认发布
- **THEN** 后端创建知识库版本
- **AND** 页面显示版本号与发布时间

#### Scenario: 发布取消

- **WHEN** 用户取消确认
- **THEN** 不发起发布请求

#### Scenario: 无可用版本

- **WHEN** 后端因没有 ready 文档而拒绝
- **THEN** 页面显示错误

### Requirement: 工具列表与创建

系统 SHALL 在所选工作空间展示工具列表，并允许有权限用户创建工具。工具列表 MUST 显示名称、状态与描述。

#### Scenario: 工具列表

- **WHEN** 用户选择工作空间
- **THEN** 显示该工作空间的工具

#### Scenario: 创建工具

- **WHEN** 有权限用户提交名称与可选描述
- **THEN** 工具出现在列表

#### Scenario: 名称冲突

- **WHEN** 名称已存在
- **THEN** 页面显示冲突错误

### Requirement: 工具版本创建

系统 SHALL 允许有权限用户为工具创建不可变版本，包含方法、地址模板、请求/响应 Schema、响应字段、风险等级、身份等级、归属要求与超时。

#### Scenario: 创建版本

- **WHEN** 有权限用户提交合法版本定义
- **THEN** 后端创建版本
- **AND** 页面显示版本号与 checksum

#### Scenario: Schema 非法

- **WHEN** 请求 Schema 或响应 Schema 不是合法 JSON
- **THEN** 页面在提交前显示字段错误
- **AND** 不发起请求

#### Scenario: 参数错误

- **WHEN** 后端返回 `PARAM_INVALID`
- **THEN** 页面显示错误
- **AND** 保留用户输入

### Requirement: 工具测试与凭证

系统 SHALL 允许有权限用户用参数测试工具，并管理工具凭证：查看掩码列表、创建凭证、吊销凭证。凭证 MUST NOT 以明文展示。

#### Scenario: 测试成功

- **WHEN** 有权限用户提交合法参数
- **THEN** 页面显示执行结果摘要

#### Scenario: 测试结果未知

- **WHEN** 后端返回 `TIMEOUT_UNKNOWN`
- **THEN** 页面提示结果未知
- **AND** 不自动重试

#### Scenario: 创建凭证

- **WHEN** 有权限用户提交 secret、header 与允许域名
- **THEN** 列表显示掩码
- **AND** 响应不含明文

#### Scenario: 吊销凭证

- **WHEN** 有权限用户确认吊销
- **THEN** 凭证状态更新
- **AND** 取消时不发请求

### Requirement: 知识库与工具权限

系统 SHALL 按 `knowledge:read/manage` 与 `tool:read/manage` 控制操作入口；隐藏入口 MUST NOT 作为授权手段，后端 403 MUST 显示为错误。

#### Scenario: 只读用户

- **WHEN** 用户只有读权限
- **THEN** 不显示创建、上传、发布、测试或凭证写操作

#### Scenario: 后端拒绝

- **WHEN** 操作被后端以 403 拒绝
- **THEN** 页面显示无权限错误
- **AND** 不把操作显示为成功
