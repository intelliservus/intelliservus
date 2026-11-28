# Spec Delta

## ADDED Requirements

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
