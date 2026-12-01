# web-console Specification

## Purpose

定义 SaaS 管理控制台的页面行为：登录后的租户、工作空间与成员管理，页面级权限感知、列表/表单/详情模式与错误处理。本能力不定义后端授权规则，也不覆盖其他管理模块页面。

## Requirements

### Requirement: 页面访问与权限感知

控制台 SHALL 只向已认证用户渲染业务页面；未认证访问 MUST 跳转登录页。导航与页面 SHALL 根据当前主体权限显示入口，隐藏入口 MUST NOT 作为授权手段；后端拒绝 MUST 在页面显示为错误。

#### Scenario: 未登录访问业务页面

- **WHEN** 未认证用户直接访问租户或工作空间页面
- **THEN** 跳转到登录页
- **AND** 不渲染业务内容

#### Scenario: 无权限访问受限页面

- **WHEN** 当前主体缺少页面要求的权限
- **THEN** 导航不显示该模块
- **AND** 直接访问时不渲染业务内容
- **AND** 不发起越权请求

#### Scenario: 后端拒绝

- **WHEN** 操作被后端以 403 拒绝
- **THEN** 页面显示无权限错误
- **AND** 不把操作显示为成功

### Requirement: 租户管理页面

平台管理员 SHALL 可在控制台查看租户列表、创建租户、查看详情、编辑名称与删除租户；租户用户 SHALL 只能看到本租户。删除 MUST 二次确认。

#### Scenario: 创建租户

- **WHEN** 平台管理员提交合法名称
- **THEN** 创建成功
- **AND** 列表出现新租户

#### Scenario: 租户用户查看列表

- **WHEN** 租户用户打开租户页面
- **THEN** 只显示本租户
- **AND** 不显示创建与删除入口

#### Scenario: 编辑租户

- **WHEN** 平台管理员修改名称并保存
- **THEN** 页面显示新名称

#### Scenario: 删除确认

- **WHEN** 平台管理员点击删除
- **THEN** 先显示二次确认
- **AND** 取消时租户不变

#### Scenario: 表单校验失败

- **WHEN** 提交的名称不符合服务端规则
- **THEN** 错误显示在对应字段下
- **AND** 保留用户输入

### Requirement: 工作空间管理页面

用户 SHALL 可在控制台查看、创建、编辑与删除其权限范围内的工作空间。平台管理员 MUST 先选择目标租户。删除 MUST 二次确认。

#### Scenario: 平台管理员选择租户

- **WHEN** 平台管理员进入工作空间页面
- **THEN** 必须先选择目标租户
- **AND** 只展示该租户的工作空间

#### Scenario: 创建与编辑工作空间

- **WHEN** 有权限用户提交合法名称
- **THEN** 创建或编辑成功
- **AND** 列表显示最新数据

#### Scenario: 删除工作空间

- **WHEN** 有权限用户确认删除
- **THEN** 工作空间从列表移除
- **AND** 取消时不删除

### Requirement: 成员管理页面

具有权限的用户 SHALL 可查看工作空间成员、修改成员角色与移除成员；本切片 MUST NOT 提供添加成员。移除 MUST 二次确认。

#### Scenario: 成员列表

- **WHEN** 有权限用户打开成员页面
- **THEN** 显示成员及其角色

#### Scenario: 修改角色

- **WHEN** 有权限用户保存新的角色
- **THEN** 列表显示新角色

#### Scenario: 移除成员

- **WHEN** 有权限用户确认移除
- **THEN** 成员从列表移除
- **AND** 取消时不变

#### Scenario: 缺少成员管理权限

- **WHEN** 当前主体缺少成员管理权限
- **THEN** 不显示修改与移除入口
- **AND** 后端仍拒绝越权操作

### Requirement: 列表与错误状态

页面 SHALL 展示加载、空与错误状态；空状态 MUST 说明下一步可执行的操作。列表加载时 SHALL 使用骨架或等价占位并标记忙状态。本切片的租户、工作空间与成员列表 MUST 直接消费现有数组接口，MUST NOT 使用 offset 或前端切片分页；服务端 `PARAM_INVALID` MUST 映射到对应字段。

#### Scenario: 加载与空列表

- **WHEN** 列表请求进行中或返回空数组
- **THEN** 分别显示骨架/忙状态与空状态
- **AND** 空状态提供创建或刷新等下一步操作

#### Scenario: 请求失败

- **WHEN** 列表请求网络失败或返回 5xx
- **THEN** 显示可重试的错误状态
- **AND** 不渲染伪造数据

#### Scenario: 参数错误

- **WHEN** 服务端返回 `PARAM_INVALID`
- **THEN** 字段错误显示在对应输入下

### Requirement: 前端安全与确认

控制台 MUST NOT 持久化 access token、refresh token、密钥或完整业务凭证；删除类操作 MUST 二次确认。

#### Scenario: 不持久化令牌

- **WHEN** 页面刷新或重新打开
- **THEN** 本地存储中没有 access token、refresh token 或密钥

#### Scenario: 危险操作确认

- **WHEN** 用户触发删除租户、工作空间或移除成员
- **THEN** 先显示确认对话框
- **AND** 取消时不发请求

### Requirement: 页面验收

该能力 SHALL 提供组件测试与端到端测试，覆盖登录后的租户、工作空间与成员主路径。

#### Scenario: 组件测试

- **WHEN** 运行控制台单元测试
- **THEN** 覆盖列表、空态、错误态、表单校验与权限隐藏

#### Scenario: 端到端测试

- **WHEN** 运行 Playwright
- **THEN** 覆盖登录 → 租户 → 工作空间 → 成员角色的主路径
- **AND** 既有登录 E2E 不回归

### Requirement: 工作空间上下文选择

业务页面 SHALL 使用应用壳层的全局工作空间范围。平台管理员 MUST 先选择租户，再选择该租户下的工作空间；租户管理员 SHALL 从本租户工作空间中选择。范围 MUST 反映在 URL 中；未确定范围时 MUST NOT 发起依赖工作空间的请求。

#### Scenario: 平台管理员选择工作空间

- **WHEN** 平台管理员选择租户后切换工作空间
- **THEN** 只看到该租户下的工作空间
- **AND** 当前页面在新范围下重新加载

#### Scenario: 租户管理员选择工作空间

- **WHEN** 租户管理员打开任一业务页面
- **THEN** 只看到本租户的工作空间
- **AND** 不能通过 URL 切换到其他租户

#### Scenario: 尚未选择工作空间

- **WHEN** URL 中没有可用工作空间
- **THEN** 页面显示范围选择提示
- **AND** 不发起依赖工作空间的请求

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

系统 SHALL 允许编辑 Agent 草稿的指令、SOP、模型参数（provider、name、temperature、max_tokens）、自治等级与接管策略。保存失败 MUST 保留用户输入；存在未保存修改时离开页面 MUST 二次确认。

#### Scenario: 保存草稿

- **WHEN** 有权限用户修改并保存草稿
- **THEN** 页面显示最新草稿

#### Scenario: 参数错误

- **WHEN** 后端返回 `PARAM_INVALID`
- **THEN** 错误显示在对应字段下
- **AND** 保留用户输入

#### Scenario: 未保存离开

- **WHEN** 用户有未保存修改并尝试离开
- **THEN** 显示确认提示
- **AND** 取消时留在当前页面且保留输入

### Requirement: Agent 版本与发布

系统 SHALL 展示版本历史，允许把当前草稿冻结为新版本、发布指定版本与回滚到指定版本。创建版本前 MUST 通过就绪检查的必填项；未设置指令时创建版本 MUST 失败并提示。发布成功后 SHALL 显示生效版本与“回到渠道”或“查看运行”入口。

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

#### Scenario: 发布成功

- **WHEN** 发布成功
- **THEN** 页面显示生效版本
- **AND** 提供回到渠道或查看运行的入口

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

系统 SHALL 允许从列表进入 Run 详情，也保留按 Run ID 直接查询。详情 MUST 显示状态、Agent、会话、模型、token 用量、耗时、Trace ID 与错误码（如有）；查询不存在或跨租户 Run MUST 显示未找到。状态 MUST 使用用户可理解的中文标签。

#### Scenario: 查询成功

- **WHEN** 用户输入存在的 Run ID
- **THEN** 页面显示 Run 详情

#### Scenario: 未找到

- **WHEN** Run 不存在或不在权限范围
- **THEN** 页面显示未找到错误

#### Scenario: 从列表进入

- **WHEN** 用户从 Run 列表点击一行
- **THEN** 打开对应详情
- **AND** 可返回保留筛选条件的列表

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

### Requirement: 审计日志查询页面

系统 SHALL 提供审计日志页面，支持按 action、decision、resourceType、actorId 与时间范围过滤。查询 MUST 使用 `audit:read` 权限；租户用户 MUST 只能看到本租户记录。

#### Scenario: 过滤查询

- **WHEN** 用户提交一个或多个过滤条件
- **THEN** 只显示满足条件的审计记录

#### Scenario: 清空过滤

- **WHEN** 用户清空过滤条件
- **THEN** 恢复显示全部可见记录

#### Scenario: 租户隔离

- **WHEN** 租户用户查询审计日志
- **THEN** 只显示本租户记录
- **AND** 不泄露其他租户记录

### Requirement: 审计 cursor 分页

审计页面 MUST 使用 cursor + limit 分页，MUST NOT 使用 offset 或前端切片。上一页/下一页 MUST 使用对应游标；过滤条件变化 MUST 重置游标。

#### Scenario: 下一页

- **WHEN** 用户点击下一页
- **THEN** 使用返回的 `next_cursor` 请求下一页
- **AND** 不重复显示上一页记录

#### Scenario: 过滤后重置

- **WHEN** 用户修改过滤条件并提交
- **THEN** 从第一页开始查询

#### Scenario: 无更多记录

- **WHEN** 没有 `next_cursor`
- **THEN** 下一页不可用

### Requirement: 审计详情

列表 SHALL 展示时间、操作者、动作、资源、决定与详情摘要；用户 MUST 能展开查看单条记录的 details JSON。

#### Scenario: 展开详情

- **WHEN** 用户展开一条审计记录
- **THEN** 显示该记录的 details 内容

#### Scenario: 空列表

- **WHEN** 查询结果为空
- **THEN** 显示空态

### Requirement: 审计错误与权限

页面 SHALL 在请求失败时显示可重试错误；缺少 `audit:read` MUST NOT 渲染业务内容；后端 403 MUST 显示为错误。

#### Scenario: 加载失败

- **WHEN** 审计查询失败
- **THEN** 显示可重试错误

#### Scenario: 无权限

- **WHEN** 当前主体缺少 `audit:read`
- **THEN** 不渲染审计内容
- **AND** 不发起越权请求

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

### Requirement: 协作页面工作空间上下文

协作页面 SHALL 基于明确选择的工作空间工作。平台管理员 MUST 先选择租户，再选择工作空间；租户管理员 SHALL 从本租户工作空间中选择。未选择工作空间时 MUST NOT 发起协作相关请求。

#### Scenario: 平台管理员选择工作空间

- **WHEN** 平台管理员打开协作页面
- **THEN** 先选择租户
- **AND** 再选择该租户下的工作空间

#### Scenario: 租户管理员选择工作空间

- **WHEN** 租户管理员打开协作页面
- **THEN** 只看到本租户的工作空间

#### Scenario: 尚未选择工作空间

- **WHEN** 用户尚未选择工作空间
- **THEN** 显示选择提示
- **AND** 不发起协作相关请求

### Requirement: 接管记录

系统 SHALL 展示工作空间的接管记录，包括会话、原因、状态、请求方、尝试次数与最后错误。列表为空或失败 MUST 显示空态或可重试错误。

#### Scenario: 接管列表

- **WHEN** 用户选择工作空间
- **THEN** 显示接管记录

#### Scenario: 空列表

- **WHEN** 工作空间没有接管记录
- **THEN** 显示空态

### Requirement: A1 草稿处理

系统 SHALL 支持按会话 ID 查询草稿，并展示草稿内容与状态。有 `run:confirm` 权限的用户 MUST 能编辑内容后确认发送，或填写原因拒绝；确认/拒绝后 MUST 刷新草稿列表。

#### Scenario: 查询草稿

- **WHEN** 用户输入会话 ID
- **THEN** 显示该会话的草稿

#### Scenario: 确认发送

- **WHEN** 有权限用户修改内容并确认
- **THEN** 调用确认接口并发送
- **AND** 草稿状态刷新

#### Scenario: 拒绝草稿

- **WHEN** 有权限用户填写原因并拒绝
- **THEN** 草稿状态变为拒绝
- **AND** 原因被提交

#### Scenario: 缺少确认权限

- **WHEN** 用户没有 `run:confirm`
- **THEN** 不显示确认与拒绝入口

### Requirement: 接管设置

系统 SHALL 展示并允许有权限用户更新工作空间的接管设置：时区、手动离线、恢复策略、离线留言提示与期望回复。保存失败 MUST 保留输入并显示错误。

#### Scenario: 查看设置

- **WHEN** 用户选择工作空间
- **THEN** 显示当前接管设置

#### Scenario: 保存设置

- **WHEN** 有权限用户修改并保存
- **THEN** 设置更新成功

#### Scenario: 保存失败

- **WHEN** 后端返回参数错误
- **THEN** 页面显示错误
- **AND** 保留用户输入

### Requirement: 离线留言队列

系统 SHALL 按状态过滤离线留言，并允许有权限用户认领与关闭。认领/关闭 MUST 刷新列表。

#### Scenario: 过滤列表

- **WHEN** 用户选择状态
- **THEN** 只显示该状态的留言

#### Scenario: 认领

- **WHEN** 有权限用户认领留言
- **THEN** 留言状态变为已认领

#### Scenario: 关闭

- **WHEN** 有权限用户关闭留言
- **THEN** 留言状态变为已关闭

### Requirement: 工具审批

系统 SHALL 展示工作空间的待审批工具执行，并允许有 `tool:approve` 权限的用户批准或填写原因拒绝。审批 MUST 刷新列表；取消确认 MUST NOT 发请求。

#### Scenario: 审批列表

- **WHEN** 用户选择工作空间
- **THEN** 显示待审批执行与风险等级

#### Scenario: 批准

- **WHEN** 有权限用户批准
- **THEN** 执行恢复并刷新列表

#### Scenario: 拒绝

- **WHEN** 有权限用户填写原因并拒绝
- **THEN** 执行置为拒绝并刷新列表

### Requirement: 协作页面权限与错误

系统 SHALL 按 `handoff:read/manage`、`run:confirm`、`tool:approve` 控制操作入口；隐藏入口 MUST NOT 作为授权手段，后端 403 MUST 显示为错误。

#### Scenario: 只读用户

- **WHEN** 用户只有读权限
- **THEN** 不显示设置保存、草稿确认/拒绝、留言认领/关闭或审批入口

#### Scenario: 后端拒绝

- **WHEN** 操作被后端以 403 拒绝
- **THEN** 页面显示无权限错误
- **AND** 不把操作显示为成功

### Requirement: Agent 知识库与工具绑定

Agent 详情页 SHALL 展示并允许有权限用户编辑草稿的知识库版本与工具版本绑定。知识库 MUST 来自当前工作空间，且只能选择已发布版本；工具 MUST 来自当前工作空间，并按工具版本选择。保存 MUST 调用既有 `PATCH /agents/{id}`。

#### Scenario: 查看当前绑定

- **WHEN** 用户打开 Agent 详情
- **THEN** 显示当前知识库版本与已绑定工具版本

#### Scenario: 选择知识库版本

- **WHEN** 用户选择知识库及其已发布版本并保存
- **THEN** 草稿保存 `knowledge_base_version_id`
- **AND** 页面显示新绑定

#### Scenario: 选择工具版本

- **WHEN** 用户勾选一个或多个工具版本并保存
- **THEN** 草稿保存 `tool_version_ids`
- **AND** 页面显示已选工具版本

#### Scenario: 清空绑定

- **WHEN** 用户清空知识库或工具选择并保存
- **THEN** 绑定被移除

#### Scenario: 无权限

- **WHEN** 用户缺少 `agent:manage`
- **THEN** 绑定只读展示
- **AND** 不显示保存入口

### Requirement: 绑定错误处理

系统 SHALL 在知识库/工具列表加载失败时显示可重试错误；保存被后端拒绝时 MUST 显示错误并保留选择。

#### Scenario: 列表加载失败

- **WHEN** 知识库、版本或工具列表加载失败
- **THEN** 显示可重试错误

#### Scenario: 保存被拒绝

- **WHEN** 后端拒绝跨工作空间或未发布版本
- **THEN** 页面显示服务端错误
- **AND** 保留用户选择

### Requirement: 工作时间与节假日编辑

协作设置 SHALL 允许有权限用户编辑 7 天工作时间表与节假日列表。每周每天 SHALL 支持零个或多个 `HH:MM` 起止时间段；节假日 SHALL 为日期列表。保存 MUST 提交 `weekly_hours` 与 `holidays`。

#### Scenario: 添加时间段

- **WHEN** 用户为某天添加起止时间并保存
- **THEN** 设置保存该时间段

#### Scenario: 删除时间段

- **WHEN** 用户删除某天的时间段并保存
- **THEN** 设置不再包含该时间段

#### Scenario: 编辑节假日

- **WHEN** 用户添加或删除节假日日期并保存
- **THEN** 设置保存最新日期列表

#### Scenario: 非法时间

- **WHEN** 起止时间格式非法或开始不早于结束
- **THEN** 页面在提交前显示字段错误

### Requirement: Chatwoot 映射配置

协作设置 SHALL 允许配置 `chatwoot_team_id` 与 `chatwoot_assignee_id`，并随设置一起保存。

#### Scenario: 保存映射

- **WHEN** 有权限用户填写 team/assignee ID 并保存
- **THEN** 设置保存这两个字段

#### Scenario: 清空映射

- **WHEN** 用户清空字段并保存
- **THEN** 对应值为空

### Requirement: 手动创建接管

协作页面 SHALL 允许有权限用户按会话 ID 手动创建接管，并可填写原因。创建成功后 MUST 刷新接管记录；失败 MUST 显示错误。

#### Scenario: 创建成功

- **WHEN** 有权限用户提交合法会话 ID 与原因
- **THEN** 调用接管接口
- **AND** 接管记录列表刷新

#### Scenario: 缺少会话 ID

- **WHEN** 用户未填写会话 ID
- **THEN** 提交按钮不可用

#### Scenario: 创建失败

- **WHEN** 后端返回 404 或 409
- **THEN** 页面显示错误
- **AND** 保留输入

### Requirement: 协作设置权限

系统 SHALL 按 `handoff:manage` 控制设置保存、时间段/节假日编辑与手动接管入口；只读角色 MUST NOT 看到写操作。

#### Scenario: 只读用户

- **WHEN** 用户缺少 `handoff:manage`
- **THEN** 设置与手动接管只读或隐藏
- **AND** 不发起写请求

### Requirement: 工作台概览

系统 SHALL 按「今日待办 → AI 运行概览 → 资源」三层组织工作台。今日待办 SHALL 优先展示需要用户处理的项目；最近运行 SHALL 使用紧凑表格呈现状态、AI 智能体、时间与耗时。平台管理员 SHALL 可看到租户与工作空间数量；租户管理员 MUST 只看到本租户范围。

#### Scenario: 工作空间概览

- **WHEN** 用户选择工作空间
- **THEN** 首先显示待接管、待确认草稿、待审批工具、离线留言与失败 Run
- **AND** AI 运行概览与资源数量位于其后
- **AND** 每个待办项可跳转到待办中心或详情

#### Scenario: 待办跳转

- **WHEN** 用户点击某个待办数量或条目
- **THEN** 跳转到待办中心或对应详情
- **AND** 保留当前工作空间范围

#### Scenario: 最近运行

- **WHEN** 工作空间有 Run
- **THEN** 以表格显示最近 Run 的状态、AI 智能体、相对时间与耗时
- **AND** 可跳转 Run 详情

#### Scenario: 平台管理员

- **WHEN** 平台管理员打开工作台
- **THEN** 额外显示租户与工作空间数量

#### Scenario: 空数据

- **WHEN** 工作空间没有对应资源或待办
- **THEN** 卡片显示 0 或空态
- **AND** 空态提供下一步操作

### Requirement: 工作台容错与快捷入口

工作台 SHALL 在部分数据加载失败时显示局部错误，不阻塞其他区域。主要导航由应用壳层提供，工作台 MUST NOT 再重复一组与导航相同的快捷入口。

#### Scenario: 局部失败

- **WHEN** 某个列表请求失败
- **THEN** 该区域显示错误
- **AND** 其他区域正常显示

#### Scenario: 快捷入口

- **WHEN** 用户需要进入其他模块
- **THEN** 使用应用壳层导航
- **AND** 工作台不重复渲染相同入口

### Requirement: 工作台范围说明

工作台 MUST NOT 展示 M6 才交付的运营指标（解决率、用量、成本）；如需展示，MUST 明确标注为未启用或跳转到运营模块。

#### Scenario: 运营指标未启用

- **WHEN** 用户查看工作台
- **THEN** 不出现伪造的解决率/成本数字
- **AND** 可显示“运营指标待启用”提示

### Requirement: 角色化导航与默认落地

系统 SHALL 按当前主体的权限渲染导航，只显示可访问模块，并分为「运营 / 配置 / 治理 / 平台」四组。系统 MUST 根据权限组合确定默认落地页；没有任何业务权限时 SHALL 显示无权限提示。

#### Scenario: 平台超管

- **WHEN** 平台超管进入控制台
- **THEN** 默认落地到租户范围页面
- **AND** 可见平台组与全部获授权模块

#### Scenario: AI 运营

- **WHEN** 主体具备 Agent、知识库、工具与模型权限
- **THEN** 默认落地到配置组中的 Agent 页面
- **AND** 不显示未获授权的平台与治理入口

#### Scenario: 客服主管

- **WHEN** 主体具备接管与审批权限但缺少 Agent 管理权限
- **THEN** 默认落地到运营组的待办或工作台
- **AND** 配置组只显示只读模块

#### Scenario: 无业务权限

- **WHEN** 主体没有任何业务模块权限
- **THEN** 导航不显示业务模块
- **AND** 页面显示无权限提示

### Requirement: 全局范围上下文

系统 SHALL 在应用壳层维护当前租户与工作空间范围，并以「租户 > 工作空间」的面包屑或范围控件呈现。范围 MUST 写入 URL 查询参数；切换范围 SHALL 保留当前页面并显示加载反馈；刷新或分享链接 MUST 还原相同范围。依赖范围的页面 MUST NOT 维护独立的范围选择状态。

#### Scenario: 切换范围

- **WHEN** 用户在壳层切换工作空间
- **THEN** 当前页面使用新范围重新加载
- **AND** URL 更新为新的 `workspace` 参数
- **AND** 页面显示局部加载反馈

#### Scenario: 刷新与分享

- **WHEN** 用户刷新或把当前链接发给同事
- **THEN** 页面按 URL 中的 `tenant` / `workspace` 还原范围

#### Scenario: 范围可见

- **WHEN** 用户查看任一业务页面
- **THEN** 壳层显示当前租户与工作空间
- **AND** 页面头部重复当前范围

#### Scenario: 范围缺失或无效

- **WHEN** URL 未带范围或范围不可访问
- **THEN** 页面显示范围选择或错误提示
- **AND** 不发起依赖范围的业务请求

### Requirement: 统一页面头部

业务页面 SHALL 使用统一头部，包含面包屑、页面标题、当前范围与主要操作。详情页面 MUST 提供返回上级列表的路径。

#### Scenario: 列表页

- **WHEN** 用户打开任一业务列表页
- **THEN** 头部显示所属分组、页面标题与当前范围

#### Scenario: 详情页

- **WHEN** 用户打开 Agent、Run 或知识库详情
- **THEN** 头部显示可返回的上级列表
- **AND** 保留进入时的范围

### Requirement: 主管待办队列

系统 SHALL 提供待办中心，聚合接管、A1 草稿、离线留言、工具审批与失败 Run，并显示各类数量。用户选中待办项后 SHALL 在不粘贴 UUID 的情况下查看详情并执行对应操作；无待办 MUST 显示空态。队列项 SHALL 提供到 Chatwoot 会话的深链，链接不可构造时 MUST 提供复制会话 ID。

#### Scenario: 队列展示

- **WHEN** 客服主管打开待办中心
- **THEN** 按类别显示待处理数量与列表
- **AND** 只查询当前工作空间的数据

#### Scenario: 处理 A1 草稿

- **WHEN** 有 `run:confirm` 权限的用户选中待确认草稿
- **THEN** 可编辑后确认发送或填写原因拒绝
- **AND** 处理后队列刷新

#### Scenario: 处理工具审批

- **WHEN** 有 `tool:approve` 权限的用户选中待审批执行
- **THEN** 可批准或填写原因拒绝
- **AND** 风险等级可见

#### Scenario: 处理离线留言

- **WHEN** 有 `handoff:manage` 权限的用户选中离线留言
- **THEN** 可认领或关闭
- **AND** 队列刷新

#### Scenario: Chatwoot 深链

- **WHEN** 配置了 Chatwoot 基础地址与账号
- **THEN** 待办项可跳转到对应会话
- **AND** 未配置时提供复制会话 ID，而不是无效链接

#### Scenario: 空队列

- **WHEN** 当前没有待办项
- **THEN** 显示空态说明
- **AND** 不展示伪造数量

### Requirement: Run 列表与筛选

系统 SHALL 在运行页默认展示当前工作空间的 Run 列表，支持按状态过滤与 cursor 分页。列表 MUST 展示状态、Agent、会话、开始时间、耗时与 token 用量，并允许进入 Run 详情；列表为空或失败 MUST 显示空态或可重试错误。

#### Scenario: 默认列表

- **WHEN** 用户打开运行页且已确定工作空间
- **THEN** 显示该工作空间的 Run 列表
- **AND** 不要求用户输入 Run ID

#### Scenario: 状态过滤与分页

- **WHEN** 用户选择状态或点击下一页
- **THEN** 只显示符合条件的 Run
- **AND** 使用 cursor 继续分页

#### Scenario: 进入详情

- **WHEN** 用户点击列表中的 Run
- **THEN** 打开该 Run 详情
- **AND** 返回列表时保留筛选与范围

### Requirement: 语义状态呈现

系统 SHALL 用用户可理解的中文标签呈现 Run 状态、R0–R3 风险、审计决定与资源状态，并通过颜色、文本与形状/图标共同区分，MUST NOT 只依赖颜色。未知状态 SHALL 原样显示并附说明，不得伪装成已知状态。

#### Scenario: Run 状态

- **WHEN** 列表或详情展示 Run
- **THEN** 显示中文状态标签
- **AND** 排队、运行中、成功、失败、取消、被替代可区分

#### Scenario: 风险等级

- **WHEN** 展示工具审批或工具版本
- **THEN** R0–R3 使用递增的风险语义
- **AND** 文字标签同时可见

#### Scenario: 审计决定

- **WHEN** 展示审计记录
- **THEN** allow 与 deny 使用不同语义色与中文文案

#### Scenario: 未知状态

- **WHEN** 服务端返回前端未识别的状态
- **THEN** 原样显示该值
- **AND** 使用中性样式，不猜测含义

### Requirement: 响应式与可访问性

控制台 SHALL 在窄屏下可导航且不产生横向页面滚动；交互元素 MUST 有可见键盘焦点；文本与背景对比度 MUST 满足 WCAG AA；动画 MUST 尊重 `prefers-reduced-motion`。

#### Scenario: 窄屏导航

- **WHEN** 视口宽度小于桌面阈值
- **THEN** 侧栏可折叠或以抽屉呈现
- **AND** 主内容不出现横向滚动

#### Scenario: 键盘操作

- **WHEN** 用户使用 Tab 键浏览
- **THEN** 当前焦点清晰可见
- **AND** 对话框打开后焦点进入对话框并可返回

#### Scenario: 减少动效

- **WHEN** 用户启用减少动效
- **THEN** 非必要过渡与入场动画不播放

### Requirement: Agent 发布工作流与就绪检查

Agent 详情 SHALL 以流程条呈现「草稿 → 就绪检查 → 创建版本 → 发布」，并显示当前步骤与下一步主操作。系统 SHALL 在发布前检查指令、模型、知识与工具绑定、渠道绑定、自治与接管设置；必填项未满足 MUST 阻止发布并显示原因与修复入口，可选项未满足 SHALL 提示但不阻止。就绪检查仅为前端提示，后端错误 MUST 原样显示。

#### Scenario: 流程状态

- **WHEN** 用户打开 Agent 详情
- **THEN** 显示草稿是否已保存、是否存在待发布版本、当前生效版本

#### Scenario: 就绪检查通过

- **WHEN** 必填项全部满足
- **THEN** 主操作可用
- **AND** 显示将发布的版本

#### Scenario: 就绪检查未通过

- **WHEN** 存在未满足项
- **THEN** 列出缺失项与修复入口
- **AND** 阻止发布，说明原因

#### Scenario: 后端拒绝

- **WHEN** 后端在创建版本或发布时返回错误
- **THEN** 页面显示后端错误
- **AND** 不把发布显示为成功

### Requirement: 导航可辨识性与术语

导航 SHALL 为模块提供图标，折叠态 MUST 使用图标与 tooltip 而不是单字缩写。未交付的模块 MUST NOT 出现在导航中。界面 SHALL 使用统一业务术语：AI 侧称「AI 智能体」，Chatwoot 人工侧称「客服」，渠道模块称「Chatwoot 接入」。

#### Scenario: 折叠导航

- **WHEN** 用户折叠侧栏
- **THEN** 每个入口显示图标
- **AND** hover 或聚焦时显示完整名称

#### Scenario: 未交付模块

- **WHEN** 评测或运营能力尚未交付
- **THEN** 导航不显示对应入口
- **AND** 直接访问时显示占位或未开放说明

#### Scenario: 术语一致

- **WHEN** 页面出现 AI 智能体或 Chatwoot 相关概念
- **THEN** AI 侧使用「AI 智能体」，人工侧使用「客服」
- **AND** 不把两者都简称为 Agent

### Requirement: 时间呈现

系统 SHALL 以 `zh-CN` 呈现时间。列表与队列 SHALL 优先显示相对时间（如「3 分钟前」），完整时间通过 tooltip 或详情显示。MUST NOT 使用浏览器默认区域格式直接渲染时间。

#### Scenario: 相对时间

- **WHEN** 列表展示最近运行、草稿或接管时间
- **THEN** 显示中文相对时间
- **AND** 悬停可看到完整本地时间

#### Scenario: 详情时间

- **WHEN** 用户打开详情页
- **THEN** 显示完整日期时间
- **AND** 标明时区
