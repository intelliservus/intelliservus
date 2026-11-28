# Spec Delta

## ADDED Requirements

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
