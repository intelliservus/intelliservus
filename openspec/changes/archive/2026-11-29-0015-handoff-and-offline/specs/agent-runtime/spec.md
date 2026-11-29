# Spec Delta

## ADDED Requirements

### Requirement: Run 完成后的接管判定

系统 SHALL 在 Run 结束后、生成草稿或发送前评估确定性接管规则；命中时 MUST 触发接管并跳过草稿生成与发送，未命中时保持既有 A1/A2 行为。

#### Scenario: 命中规则

- **WHEN** Run 结果为无依据、连续工具失败、身份不足或高风险拒绝
- **THEN** 触发接管
- **AND** 不创建回复草稿、不发送

#### Scenario: 未命中规则

- **WHEN** Run 正常完成且无接管条件
- **THEN** 按自治等级生成草稿或自动发送

#### Scenario: 接管后静默

- **WHEN** 会话处于 `pending_handoff`/`awaiting_human`/`human_processing`
- **THEN** 后续 Run 不产生公开回复
- **AND** 发送门禁返回拒绝原因
