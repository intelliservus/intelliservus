# Spec Delta

## ADDED Requirements

### Requirement: 检索注入上下文

系统 SHALL 在版本快照绑定了知识库版本时先执行检索，并把结果作为独立的数据块注入上下文；检索块 MUST 受 §7.3 的 4,000 tokens 预算约束。

#### Scenario: 注入检索结果

- **WHEN** Agent 版本绑定了知识库版本且检索有结果
- **THEN** 上下文包含带来源编号的检索块
- **AND** 检索块超出预算时按片段截断并记录

#### Scenario: 未绑定知识库

- **WHEN** 版本快照没有绑定知识库版本
- **THEN** 不执行检索
- **AND** Run 仍按原流程完成

### Requirement: Run 记录引用与无依据

系统 SHALL 把检索得到的引用与检索摘要持久化到 Run，并在无依据时记录标记；引用 MUST 可经 `GET /agent-runs/{id}` 读取。

#### Scenario: 记录引用

- **WHEN** Run 使用了检索结果
- **THEN** Run 记录引用列表（文档版本、chunk、标题/页码、片段）
- **AND** 记录查询、候选数与耗时

#### Scenario: 无依据

- **WHEN** 检索判定为无依据
- **THEN** Run 标记 `retrieval_empty`
- **AND** 引用列表为空

#### Scenario: 查询引用

- **WHEN** 调用者读取 Run
- **THEN** 返回引用列表与检索摘要
