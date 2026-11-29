# Spec Delta

## ADDED Requirements

### Requirement: 接管同步的 Chatwoot 操作

系统 SHALL 为接管提供标签、会话状态、摘要 private note 与可选分配的 Chatwoot 操作；所有请求经统一出站组件的 `platform` 档，错误按可重试/永久分类返回。

#### Scenario: 添加接管标签

- **WHEN** 接管同步执行
- **THEN** 会话添加 `ai-handoff` 标签
- **AND** 状态置为 `open`

#### Scenario: 可选分配

- **WHEN** 配置了团队或客服 ID
- **THEN** 调用分配接口
- **AND** 未配置时跳过

#### Scenario: 上游错误

- **WHEN** Chatwoot 返回 5xx/429
- **THEN** 返回可重试错误
- **AND** 由同步任务退避重试
