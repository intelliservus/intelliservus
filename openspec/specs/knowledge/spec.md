# knowledge Specification

## Purpose

定义知识库如何从文件或网页摄取内容、如何切分与向量化、如何以不可变版本保存并可追溯来源，以及如何发布为可供 Agent 版本引用的知识库快照。本能力不负责检索与引用。

## Requirements

### Requirement: 知识库与文档

系统 SHALL 以工作空间为边界管理知识库与文档；同一 Workspace 内知识库名称 MUST 唯一。

#### Scenario: 创建知识库

- **WHEN** 租户管理员创建知识库并提供名称
- **THEN** 返回 201 与知识库标识
- **AND** 知识库归属当前租户与工作空间

#### Scenario: 名称重复

- **WHEN** 同一 Workspace 内创建同名知识库
- **THEN** 返回 409 `RESOURCE_CONFLICT`

#### Scenario: 列出来源可追踪的文档

- **WHEN** 调用者查询知识库的文档
- **THEN** 每个文档返回来源类型（文件或 URL）、来源标识、状态与最新版本号

### Requirement: 文档来源与输入校验

系统 MUST 接受文件与 URL 两类来源，并在入库前完成校验：文件按魔数嗅探类型、限制大小与压缩包规模；URL 只允许 http/https、端口 80/443、跳转 ≤5 次、响应体 ≤5MB、超时 15s。

#### Scenario: 合法文件

- **WHEN** 上传 PDF、DOCX、Markdown、TXT 或 HTML 文件且大小在限制内
- **THEN** 接受并创建摄取任务

#### Scenario: 伪造扩展名

- **WHEN** 文件扩展名与魔数嗅探结果不符
- **THEN** 返回 400 `PARAM_INVALID`
- **AND** 不创建文档版本

#### Scenario: 非法 URL

- **WHEN** URL 使用非 http/https、指向内网/回环/链路本地地址，或跳转超过 5 次
- **THEN** 拒绝抓取并记录安全判定
- **AND** 不创建文档版本

#### Scenario: URL 响应过大或超时

- **WHEN** 抓取响应超过 5MB 或超过 15s
- **THEN** 任务失败并记录原因

### Requirement: 摄取任务可重入

系统 SHALL 把摄取持久化为带阶段、进度与错误的作业。失败 MUST 从当前阶段重试，且不得重复生成已完成的切分与向量。

#### Scenario: 阶段推进

- **WHEN** 任务从解析推进到切分与向量化
- **THEN** 每个阶段完成后更新进度

#### Scenario: 阶段失败后重试

- **WHEN** embedding 阶段失败并重试
- **THEN** 复用已生成的切分
- **AND** 不重复写入已有 chunk

### Requirement: 解析与切分

系统 SHALL 在受限子进程中解析文档，按 400–600 tokens、重叠 80 切分，并保留可定位元数据（标题路径、页码、字符区间）。

#### Scenario: 解析受支持格式

- **WHEN** 摄取 PDF、DOCX、Markdown、TXT 或 HTML
- **THEN** 提取纯文本并记录解析结果

#### Scenario: 超限文档

- **WHEN** 解析超过时间或内存上限
- **THEN** 任务失败并记录 `PARSE_LIMIT_EXCEEDED`
- **AND** 不影响其他任务

#### Scenario: 切分元数据

- **WHEN** 生成 chunk
- **THEN** 每个 chunk 带索引、标题路径、页码（如可得）与字符区间
- **AND** chunk 长度落在配置的上下界内

### Requirement: 向量化

系统 SHALL 通过统一的 embedding 客户端为每个 chunk 生成 1024 维向量并记录所用模型；模型不可用时 MUST 让任务失败且不写入半成品。

#### Scenario: 生成向量

- **WHEN** embedding 调用成功
- **THEN** chunk 写入 `embedding` 与关键词索引
- **AND** 文档版本记录模型标识

#### Scenario: 模型不可用

- **WHEN** embedding 超时或返回错误
- **THEN** 任务停留在向量化阶段并记录错误
- **AND** 不生成文档版本

### Requirement: 文档版本不可变

系统 SHALL 为每次成功摄取生成不可变的文档版本，包含内容 checksum；chunk MUST NOT 跨版本复用。

#### Scenario: 生成版本

- **WHEN** 摄取成功
- **THEN** 生成递增版本号与 checksum
- **AND** 原有版本及其 chunk 保持不变

#### Scenario: 重复上传同一内容

- **WHEN** 同一来源以相同内容再次摄取
- **THEN** 允许生成新版本
- **AND** 旧版本的 chunk 不被覆盖

### Requirement: 发布快照

系统 SHALL 把选定的就绪文档版本固化为新的 `KnowledgeBaseVersion`；快照一旦生成 MUST NOT 修改。

#### Scenario: 发布知识库版本

- **WHEN** 调用者发布知识库
- **THEN** 生成递增的 `version_no` 与文档版本快照
- **AND** 返回该版本的标识

#### Scenario: 未就绪版本

- **WHEN** 发布请求包含未就绪或不属于该知识库的文档版本
- **THEN** 返回 400 `PARAM_INVALID`

#### Scenario: 历史快照不变

- **WHEN** 后续再次发布
- **THEN** 既有 `KnowledgeBaseVersion` 的快照与内容保持不变

### Requirement: 来源可追溯

系统 MUST 记录每个文档与版本的来源、上传者、checksum、存储位置与解析结果，供审计与排查。

#### Scenario: 追溯一次摄取

- **WHEN** 查看文档版本
- **THEN** 可读到来源标识、checksum、存储键与创建者
- **AND** 可定位到原始文件

### Requirement: 授权与隔离

知识库端点 MUST 校验 `knowledge:read` 或 `knowledge:manage`；跨租户访问 MUST 拒绝，向量与 chunk 的读写 MUST 带租户与工作空间条件。

#### Scenario: 缺少权限

- **WHEN** 调用者没有对应权限点
- **THEN** 返回 403 `AUTH_FORBIDDEN`
- **AND** 写入 `decision = deny` 的审计记录

#### Scenario: 跨租户访问

- **WHEN** 调用者访问其他租户的知识库或文档
- **THEN** 返回 404 或 403
- **AND** 响应不泄露资源是否存在

### Requirement: 检索范围限定

系统 MUST 只在目标知识库版本包含的文档版本内检索，并同时限定租户与工作空间；MUST NOT 返回其他版本或其他租户的 chunk。

#### Scenario: 在版本快照内检索

- **WHEN** 使用某个 `KnowledgeBaseVersion` 发起检索
- **THEN** 结果只包含该版本快照内文档版本的 chunk

#### Scenario: 跨租户检索

- **WHEN** 另一租户的 chunk 与查询语义相近
- **THEN** 结果为空
- **AND** 不泄露该 chunk 是否存在

### Requirement: 混合检索与融合

系统 SHALL 同时执行向量检索与关键词检索（各取 top-40），用 RRF（k=60）融合后返回 top-8；关键词检索在中文场景使用 `pg_trgm` 兜底。

#### Scenario: 混合召回

- **WHEN** 查询同时命中向量与关键词结果
- **THEN** 融合结果包含两者的候选
- **AND** 返回条数不超过配置的 top-k

#### Scenario: 仅关键词命中

- **WHEN** 向量相似度不高但关键词精确匹配
- **THEN** 该 chunk 仍出现在融合结果中

### Requirement: 无依据判定

系统 MUST 在最高向量相似度低于阈值（默认 0.35）时判定为无依据，返回空结果并标记，不得用低相关片段拼凑答案。

#### Scenario: 低于阈值

- **WHEN** 所有候选的向量相似度都低于阈值
- **THEN** 检索返回空结果
- **AND** 结果标记为无依据

#### Scenario: 达到阈值

- **WHEN** 至少一个候选达到阈值
- **THEN** 正常返回融合后的结果

### Requirement: 引用可定位

系统 SHALL 为每条检索结果返回可定位引用：文档版本、chunk 标识、标题路径、页码（如可得）与片段；引用 MUST 能回溯到 `document_version` 与 `chunk`。

#### Scenario: 引用包含定位信息

- **WHEN** 检索返回结果
- **THEN** 每条引用包含文档版本与 chunk 标识
- **AND** 包含标题路径或页码等定位信息

#### Scenario: 引用可回溯

- **WHEN** 用引用中的标识查询
- **THEN** 能定位到对应的文档版本与 chunk

### Requirement: 向量化经网关并记账

系统 SHALL 通过模型网关生成摄取与检索使用的向量，并按租户与工作空间记录 embedding 用量；同一知识库 MUST 保持同模型同维度。

#### Scenario: 摄取向量化

- **WHEN** 摄取阶段生成 chunk 向量
- **THEN** 调用经网关完成
- **AND** 用量记录带租户与工作空间

#### Scenario: 查询向量

- **WHEN** 检索生成查询向量
- **THEN** 使用与摄取相同的模型与维度
- **AND** 记录查询的 embedding 用量

### Requirement: 知识库版本历史查询

系统 SHALL 提供 `GET /kb/{id}/versions`，返回知识库的发布版本，按 `version_no` 升序。每个版本 MUST 包含版本号、发布时间与快照摘要。权限 MUST 校验 `knowledge:read`，跨租户/跨工作空间 MUST 不可见。

#### Scenario: 版本列表

- **WHEN** 有权限用户请求知识库版本
- **THEN** 返回版本号、发布时间与文档版本快照摘要

#### Scenario: 空版本

- **WHEN** 知识库尚未发布
- **THEN** 返回空数组

#### Scenario: 知识库不存在

- **WHEN** 知识库不存在或不在权限范围
- **THEN** 返回 404
