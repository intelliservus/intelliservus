# web-console Specification

## ADDED Requirements

### Requirement: 导航可辨识性与术语

导航 SHALL 为模块提供图标，折叠态 MUST 使用图标与 tooltip 而不是单字缩写。未交付的模块 MUST NOT 出现在导航中。界面 SHALL 使用统一业务术语：AI 侧称「AI 智能体」，Chatwoot 人工侧称「客服」，渠道模块称「Chatwoot 接入」。

#### Scenario: 折叠导航

- **WHEN** 用户折叠侧栏
- **THEN** 每个入口显示图标
- **AND** hover 或聚焦时显示完整名称

#### Scenario: 未交付模块

- **WHEN** 评测或运营能力尚未交付
- **THEN** 导航不显示对应入口
- **AND** 直接访问时显示占位或未开放说明

#### Scenario: 术语一致

- **WHEN** 页面出现 AI 智能体或 Chatwoot 相关概念
- **THEN** AI 侧使用「AI 智能体」，人工侧使用「客服」
- **AND** 不把两者都简称为 Agent

### Requirement: 时间呈现

系统 SHALL 以 `zh-CN` 呈现时间。列表与队列 SHALL 优先显示相对时间（如「3 分钟前」），完整时间通过 tooltip 或详情显示。MUST NOT 使用浏览器默认区域格式直接渲染时间。

#### Scenario: 相对时间

- **WHEN** 列表展示最近运行、草稿或接管时间
- **THEN** 显示中文相对时间
- **AND** 悬停可看到完整本地时间

#### Scenario: 详情时间

- **WHEN** 用户打开详情页
- **THEN** 显示完整日期时间
- **AND** 标明时区

## MODIFIED Requirements

### Requirement: 全局范围上下文

系统 SHALL 在应用壳层维护当前租户与工作空间范围，并以「租户 > 工作空间」的面包屑或范围控件呈现。范围 MUST 写入 URL 查询参数；切换范围 SHALL 保留当前页面并显示加载反馈；刷新或分享链接 MUST 还原相同范围。依赖范围的页面 MUST NOT 维护独立的范围选择状态。

#### Scenario: 切换范围

- **WHEN** 用户在壳层切换工作空间
- **THEN** 当前页面使用新范围重新加载
- **AND** URL 更新为新的 `workspace` 参数
- **AND** 页面显示局部加载反馈

#### Scenario: 刷新与分享

- **WHEN** 用户刷新或把当前链接发给同事
- **THEN** 页面按 URL 中的 `tenant` / `workspace` 还原范围

#### Scenario: 范围可见

- **WHEN** 用户查看任一业务页面
- **THEN** 壳层显示当前租户与工作空间
- **AND** 页面头部重复当前范围

#### Scenario: 范围缺失或无效

- **WHEN** URL 未带范围或范围不可访问
- **THEN** 页面显示范围选择或错误提示
- **AND** 不发起依赖范围的业务请求

### Requirement: 工作台概览

系统 SHALL 按「今日待办 → AI 运行概览 → 资源」三层组织工作台。今日待办 SHALL 优先展示需要用户处理的项目；最近运行 SHALL 使用紧凑表格呈现状态、AI 智能体、时间与耗时。平台管理员 SHALL 可看到租户与工作空间数量；租户管理员 MUST 只看到本租户范围。

#### Scenario: 工作空间概览

- **WHEN** 用户选择工作空间
- **THEN** 首先显示待接管、待确认草稿、待审批工具、离线留言与失败 Run
- **AND** AI 运行概览与资源数量位于其后
- **AND** 每个待办项可跳转到待办中心或详情

#### Scenario: 待办跳转

- **WHEN** 用户点击某个待办数量或条目
- **THEN** 跳转到待办中心或对应详情
- **AND** 保留当前工作空间范围

#### Scenario: 最近运行

- **WHEN** 工作空间有 Run
- **THEN** 以表格显示最近 Run 的状态、AI 智能体、相对时间与耗时
- **AND** 可跳转 Run 详情

#### Scenario: 平台管理员

- **WHEN** 平台管理员打开工作台
- **THEN** 额外显示租户与工作空间数量

#### Scenario: 空数据

- **WHEN** 工作空间没有对应资源或待办
- **THEN** 卡片显示 0 或空态
- **AND** 空态提供下一步操作

### Requirement: 工作台容错与快捷入口

工作台 SHALL 在部分数据加载失败时显示局部错误，不阻塞其他区域。主要导航由应用壳层提供，工作台 MUST NOT 再重复一组与导航相同的快捷入口。

#### Scenario: 局部失败

- **WHEN** 某个列表请求失败
- **THEN** 该区域显示错误
- **AND** 其他区域正常显示

#### Scenario: 快捷入口

- **WHEN** 用户需要进入其他模块
- **THEN** 使用应用壳层导航
- **AND** 工作台不重复渲染相同入口
