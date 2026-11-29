# Spec Delta

## ADDED Requirements

### Requirement: 会话事件反向同步

系统 SHALL 处理 `conversation_updated` / `conversation_status_changed` 事件：人工 assignee 触发 `human_processing`，resolved/closed 触发恢复策略；`agent_bot` assignee MUST NOT 视为接管。事件 MUST 幂等，重复投递不重复迁移。

#### Scenario: 人工分配

- **WHEN** 事件显示 assignee 类型为 `user`
- **THEN** 会话进入 `human_processing`
- **AND** 记录接管时间与来源

#### Scenario: 机器人分配

- **WHEN** assignee 类型为 `agent_bot`
- **THEN** 不改变会话状态

#### Scenario: 关闭事件

- **WHEN** 事件显示会话 resolved/closed
- **THEN** 按恢复策略迁移
- **AND** 重复事件不重复执行副作用
