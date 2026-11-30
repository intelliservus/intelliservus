# knowledge Specification

## ADDED Requirements

### Requirement: 知识库版本历史查询

系统 SHALL 提供 `GET /kb/{id}/versions`，返回知识库的发布版本，按 `version_no` 升序。每个版本 MUST 包含版本号、发布时间与快照摘要。权限 MUST 校验 `knowledge:read`，跨租户/跨工作空间 MUST 不可见。

#### Scenario: 版本列表

- **WHEN** 有权限用户请求知识库版本
- **THEN** 返回版本号、发布时间与文档版本快照摘要

#### Scenario: 空版本

- **WHEN** 知识库尚未发布
- **THEN** 返回空数组

#### Scenario: 知识库不存在

- **WHEN** 知识库不存在或不在权限范围
- **THEN** 返回 404
