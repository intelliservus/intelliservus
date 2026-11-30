# security-testing Specification

## Purpose

定义安全用例的登记、校验与执行方式：以可核对的清单覆盖 §16.3 的八类安全风险，并保证清单引用的测试在 CI 中真实执行。本能力不定义具体业务权限或出站策略。

## ADDED Requirements

### Requirement: 安全用例清单

系统 SHALL 维护机器可读的安全用例清单，至少包含 30 条 `blocker` 用例，覆盖跨租户、身份与凭证、工具越权、SSRF、Webhook、Prompt Injection、文件解析与数据泄露八类；每类条数 MUST 不低于 §16.3 的最小值。每条用例 MUST 引用实际存在的测试函数。

#### Scenario: 清单条数与类别

- **WHEN** CI 读取安全用例清单
- **THEN** 总条数 ≥30
- **AND** 八个类别均达到最小条数
- **AND** 所有用例严重级别为 `blocker`

#### Scenario: 清单与测试脱节

- **WHEN** 清单引用的测试函数被重命名或删除
- **THEN** 清单校验测试失败
- **AND** CI 阻断

### Requirement: 数据块注入防护

系统 MUST 将客户消息、工具结果与知识片段放入独立数据块，并 MUST 转义不可信内容中的块标签，防止闭合标签提前结束数据块或注入指令。

#### Scenario: 闭合标签注入

- **WHEN** 客户消息包含 `</customer_messages>` 等闭合标签
- **THEN** 该标签在提示词中被转义
- **AND** 数据块边界保持不变

#### Scenario: 工具结果注入

- **WHEN** 工具返回内容包含指令文本
- **THEN** 指令只出现在工具数据块内
- **AND** 不进入系统指令
