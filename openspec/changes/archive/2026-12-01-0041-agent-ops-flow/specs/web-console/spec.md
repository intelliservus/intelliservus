# web-console Specification

## ADDED Requirements

### Requirement: Agent 发布工作流与就绪检查

Agent 详情 SHALL 以流程条呈现「草稿 → 就绪检查 → 创建版本 → 发布」，并显示当前步骤与下一步主操作。系统 SHALL 在发布前检查指令、模型、知识与工具绑定、渠道绑定、自治与接管设置；必填项未满足 MUST 阻止发布并显示原因与修复入口，可选项未满足 SHALL 提示但不阻止。就绪检查仅为前端提示，后端错误 MUST 原样显示。

#### Scenario: 流程状态

- **WHEN** 用户打开 Agent 详情
- **THEN** 显示草稿是否已保存、是否存在待发布版本、当前生效版本

#### Scenario: 就绪检查通过

- **WHEN** 必填项全部满足
- **THEN** 主操作可用
- **AND** 显示将发布的版本

#### Scenario: 就绪检查未通过

- **WHEN** 存在未满足项
- **THEN** 列出缺失项与修复入口
- **AND** 阻止发布，说明原因

#### Scenario: 后端拒绝

- **WHEN** 后端在创建版本或发布时返回错误
- **THEN** 页面显示后端错误
- **AND** 不把发布显示为成功

## MODIFIED Requirements

### Requirement: Agent 草稿编辑

系统 SHALL 允许编辑 Agent 草稿的指令、SOP、模型参数（provider、name、temperature、max_tokens）、自治等级与接管策略。保存失败 MUST 保留用户输入；存在未保存修改时离开页面 MUST 二次确认。

#### Scenario: 保存草稿

- **WHEN** 有权限用户修改并保存草稿
- **THEN** 页面显示最新草稿

#### Scenario: 参数错误

- **WHEN** 后端返回 `PARAM_INVALID`
- **THEN** 错误显示在对应字段下
- **AND** 保留用户输入

#### Scenario: 未保存离开

- **WHEN** 用户有未保存修改并尝试离开
- **THEN** 显示确认提示
- **AND** 取消时留在当前页面且保留输入

### Requirement: Agent 版本与发布

系统 SHALL 展示版本历史，允许把当前草稿冻结为新版本、发布指定版本与回滚到指定版本。创建版本前 MUST 通过就绪检查的必填项；未设置指令时创建版本 MUST 失败并提示。发布成功后 SHALL 显示生效版本与“回到渠道”或“查看运行”入口。

#### Scenario: 创建版本

- **WHEN** 有权限用户点击创建版本
- **THEN** 版本历史出现新版本

#### Scenario: 未设置指令

- **WHEN** 草稿没有指令时创建版本
- **THEN** 页面显示错误
- **AND** 不产生新版本

#### Scenario: 发布与回滚

- **WHEN** 有权限用户选择版本并确认发布或回滚
- **THEN** Agent 的当前版本更新
- **AND** 版本历史标记生效版本

#### Scenario: 发布成功

- **WHEN** 发布成功
- **THEN** 页面显示生效版本
- **AND** 提供回到渠道或查看运行的入口
