# web-console Specification

## Purpose

定义 SaaS 管理控制台的页面行为：登录后的租户、工作空间与成员管理，页面级权限感知、列表/表单/详情模式与错误处理。本能力不定义后端授权规则，也不覆盖其他管理模块页面。

## ADDED Requirements

### Requirement: 页面访问与权限感知

控制台 SHALL 只向已认证用户渲染业务页面；未认证访问 MUST 跳转登录页。页面 SHALL 根据当前主体权限显示操作入口，但隐藏入口 MUST NOT 作为授权手段；后端拒绝 MUST 在页面显示为错误。

#### Scenario: 未登录访问业务页面

- **WHEN** 未认证用户直接访问租户或工作空间页面
- **THEN** 跳转到登录页
- **AND** 不渲染业务内容

#### Scenario: 无权限访问受限页面

- **WHEN** 当前主体缺少页面要求的权限
- **THEN** 不渲染业务内容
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

页面 SHALL 展示加载、空与错误状态；本切片的租户、工作空间与成员列表 MUST 直接消费现有数组接口，MUST NOT 使用 offset 或前端切片分页；服务端 `PARAM_INVALID` MUST 映射到对应字段。

#### Scenario: 加载与空列表

- **WHEN** 列表请求进行中或返回空数组
- **THEN** 分别显示加载状态与空状态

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
