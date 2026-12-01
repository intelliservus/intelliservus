# local-bootstrap Specification

## Purpose

定义本地与开发环境从零启动系统的行为：数据库迁移、初始管理员、前端访问 API 的方式与安全边界，使任何人无需等待生产化任务即可在页面上完成基本功能验收。

## ADDED Requirements

### Requirement: 启动自动迁移

系统 SHALL 在本地/开发环境提供服务前应用全部未执行的数据库迁移。迁移失败时 MUST 终止启动并输出错误，MUST NOT 以未迁移的 schema 对外服务。迁移 SHALL 幂等，可安全重复启动。

#### Scenario: 首次启动

- **WHEN** 数据库为空且本地服务启动
- **THEN** 自动应用全部迁移
- **AND** 服务在迁移完成后开始监听

#### Scenario: 重复启动

- **WHEN** 数据库已应用全部迁移后再次启动
- **THEN** 迁移步骤不重复执行
- **AND** 服务正常启动

#### Scenario: 迁移失败

- **WHEN** 任一迁移执行失败
- **THEN** 服务不进入监听状态
- **AND** 输出包含失败迁移标识的错误

### Requirement: 管理员引导

系统 SHALL 支持在启动时按显式配置创建平台管理员账号。账号已存在时 MUST NOT 修改其密码或角色。未提供引导配置时 SHALL 跳过创建，不视为错误。

#### Scenario: 创建管理员

- **WHEN** 配置了引导邮箱与密码且该邮箱不存在
- **THEN** 创建一个可登录的平台管理员
- **AND** 密码以现有 Argon2id 方式存储

#### Scenario: 重复引导

- **WHEN** 引导邮箱已存在
- **THEN** 不创建新账号
- **AND** 不修改已有密码或权限

#### Scenario: 缺少配置

- **WHEN** 未配置引导邮箱或密码
- **THEN** 跳过管理员创建
- **AND** 服务继续启动

### Requirement: 引导安全边界

管理员引导 MUST NOT 在生产环境使用默认凭据。引导密码 MUST NOT 写入日志、审计详情、镜像或代码注释。默认凭据只允许出现在明确标注为本地开发的配置中。

#### Scenario: 生产环境未配置

- **WHEN** 生产环境未显式配置引导凭据
- **THEN** 不创建任何账号
- **AND** 不启用默认密码

#### Scenario: 密码不落日志

- **WHEN** 引导执行成功或失败
- **THEN** 日志中不出现明文密码

#### Scenario: 已有账号不被覆盖

- **WHEN** 引导邮箱对应的账号已存在
- **THEN** 保持原密码与权限不变

### Requirement: 开发环境 API 可达

`pnpm dev` SHALL 将 `/api/v1` 请求代理到本地 `saas-api`，使浏览器以同源方式访问 API。容器化部署 SHALL 继续由 nginx 代理。该代理 MUST NOT 进入生产构建产物。

#### Scenario: 本地开发

- **WHEN** 开发者运行 `pnpm dev` 并访问控制台
- **THEN** `/api/v1` 请求转发到本地 API
- **AND** 登录与列表请求可用

#### Scenario: 生产构建

- **WHEN** 构建生产静态资源
- **THEN** 不包含开发代理配置
- **AND** 仍由 nginx 转发 `/api/v1`

### Requirement: 可选模型配置透传

本地 compose SHALL 将 `.env` 中的模型与嵌入配置传递给 API 与 Worker。未配置时 MUST 保持现有失败语义，MUST NOT 使用内置默认密钥或伪造成功结果。

#### Scenario: 配置模型密钥

- **WHEN** `.env` 提供模型地址与密钥
- **THEN** API 与 Worker 收到对应环境变量
- **AND** Run 可调用真实模型

#### Scenario: 未配置密钥

- **WHEN** `.env` 未提供模型密钥
- **THEN** 不注入任何默认密钥
- **AND** 依赖模型的 Run 按现有失败语义结束

### Requirement: 本地验收路径

文档 SHALL 提供从零启动、登录与页面验收的步骤。该路径 MUST NOT 依赖 M7 的压测、OpenTelemetry、告警或评测门禁任务。

#### Scenario: 从零启动

- **WHEN** 新环境按文档执行启动命令
- **THEN** 迁移与管理员引导自动完成
- **AND** 可使用文档中的本地凭据登录

#### Scenario: 页面验收

- **WHEN** 登录后访问工作台与管理页面
- **THEN** 可创建租户、工作空间与 Agent 等基础数据
- **AND** 无需先完成 M7 任务
