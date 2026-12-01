# web-console Specification

## ADDED Requirements

### Requirement: 语义状态呈现

系统 SHALL 用用户可理解的中文标签呈现 Run 状态、R0–R3 风险、审计决定与资源状态，并通过颜色、文本与形状/图标共同区分，MUST NOT 只依赖颜色。未知状态 SHALL 原样显示并附说明，不得伪装成已知状态。

#### Scenario: Run 状态

- **WHEN** 列表或详情展示 Run
- **THEN** 显示中文状态标签
- **AND** 排队、运行中、成功、失败、取消、被替代可区分

#### Scenario: 风险等级

- **WHEN** 展示工具审批或工具版本
- **THEN** R0–R3 使用递增的风险语义
- **AND** 文字标签同时可见

#### Scenario: 审计决定

- **WHEN** 展示审计记录
- **THEN** allow 与 deny 使用不同语义色与中文文案

#### Scenario: 未知状态

- **WHEN** 服务端返回前端未识别的状态
- **THEN** 原样显示该值
- **AND** 使用中性样式，不猜测含义

### Requirement: 响应式与可访问性

控制台 SHALL 在窄屏下可导航且不产生横向页面滚动；交互元素 MUST 有可见键盘焦点；文本与背景对比度 MUST 满足 WCAG AA；动画 MUST 尊重 `prefers-reduced-motion`。

#### Scenario: 窄屏导航

- **WHEN** 视口宽度小于桌面阈值
- **THEN** 侧栏可折叠或以抽屉呈现
- **AND** 主内容不出现横向滚动

#### Scenario: 键盘操作

- **WHEN** 用户使用 Tab 键浏览
- **THEN** 当前焦点清晰可见
- **AND** 对话框打开后焦点进入对话框并可返回

#### Scenario: 减少动效

- **WHEN** 用户启用减少动效
- **THEN** 非必要过渡与入场动画不播放

## MODIFIED Requirements

### Requirement: 列表与错误状态

页面 SHALL 展示加载、空与错误状态；空状态 MUST 说明下一步可执行的操作。列表加载时 SHALL 使用骨架或等价占位并标记忙状态。本切片的租户、工作空间与成员列表 MUST 直接消费现有数组接口，MUST NOT 使用 offset 或前端切片分页；服务端 `PARAM_INVALID` MUST 映射到对应字段。

#### Scenario: 加载与空列表

- **WHEN** 列表请求进行中或返回空数组
- **THEN** 分别显示骨架/忙状态与空状态
- **AND** 空状态提供创建或刷新等下一步操作

#### Scenario: 请求失败

- **WHEN** 列表请求网络失败或返回 5xx
- **THEN** 显示可重试的错误状态
- **AND** 不渲染伪造数据

#### Scenario: 参数错误

- **WHEN** 服务端返回 `PARAM_INVALID`
- **THEN** 字段错误显示在对应输入下
