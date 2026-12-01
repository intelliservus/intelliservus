# web-console Specification

## ADDED Requirements

### Requirement: 工作台概览

系统 SHALL 提供工作台页面，基于所选工作空间展示关键计数与最近运行。平台管理员 SHALL 可看到租户与工作空间数量；租户管理员 MUST 只看到本租户范围。

#### Scenario: 工作空间概览

- **WHEN** 用户选择工作空间
- **THEN** 显示渠道、Agent、知识库、工具数量
- **AND** 显示待接管、离线留言、待审批工具数量

#### Scenario: 最近运行

- **WHEN** 工作空间有 Run
- **THEN** 显示最近若干 Run 的状态与时间
- **AND** 可跳转 Run 详情

#### Scenario: 平台管理员

- **WHEN** 平台管理员打开工作台
- **THEN** 额外显示租户与工作空间数量

#### Scenario: 空数据

- **WHEN** 工作空间没有对应资源
- **THEN** 卡片显示 0 或空态

### Requirement: 工作台容错与快捷入口

工作台 SHALL 在部分数据加载失败时显示局部错误，不阻塞其他区域；SHALL 提供到主要模块的快捷入口。

#### Scenario: 局部失败

- **WHEN** 某个列表请求失败
- **THEN** 该区域显示错误
- **AND** 其他区域正常显示

#### Scenario: 快捷入口

- **WHEN** 用户点击卡片或入口
- **THEN** 跳转到对应模块页面

### Requirement: 工作台范围说明

工作台 MUST NOT 展示 M6 才交付的运营指标（解决率、用量、成本）；如需展示，MUST 明确标注为未启用或跳转到运营模块。

#### Scenario: 运营指标未启用

- **WHEN** 用户查看工作台
- **THEN** 不出现伪造的解决率/成本数字
- **AND** 可显示“运营指标待启用”提示
