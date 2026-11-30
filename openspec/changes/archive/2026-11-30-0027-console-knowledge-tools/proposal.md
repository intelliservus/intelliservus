# Proposal

## Why

`0026` 已交付渠道与 Agent 页面，知识库与工具仍是占位页。M2 的知识摄取/版本发布、M3 的工具定义/测试/凭证只能通过 API 验证，无法从控制台完成配置与演示。本变更沿用现有页面模式，交付知识库与工具两个模块。

## What Changes

- 知识库页面：选择工作空间；知识库列表与创建；文档列表；上传文件或 URL 摄取；查看文档版本；发布知识库快照。
- 工具页面：选择工作空间；工具列表与创建；创建工具版本（方法、地址模板、请求/响应 Schema、风险等级、身份等级、超时）；测试工具；凭证列表、创建与吊销。
- 前端客户端支持 `multipart/form-data` 上传。
- 权限感知：`knowledge:read/manage`、`tool:read/manage`。
- Vitest + MSW 页面测试与 Playwright 知识库/工具主路径。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `web-console`: 增加知识库管理页面与工具管理页面。

## Impact

- 代码：`apps/web-console/src/features/knowledge/`、`features/tools/`，以及 `api/client.ts` 的 FormData 支持。
- 接口：仅消费既有 `/api/v1` 知识库与工具端点，不新增后端接口。
- 依赖：复用 `WorkspacePicker`、页面状态、确认对话框、表单封装与生成类型。
- 数据：无后端数据模型变更。

## Out of Scope

- 工具版本历史列表：后端没有 `GET /tools/{id}/versions`，本切片只支持创建版本。
- 工具执行记录列表：后端没有公开的执行记录查询端点。
- 知识库/文档删除：后端未提供删除端点。
- 文档内容编辑、重新解析、批量上传、进度实时刷新。
- cursor 分页：知识库、文档、工具列表仍消费现有数组接口。

## Acceptance

- 知识库页面可创建知识库、上传文件或 URL、查看文档与版本、发布快照。
- 工具页面可创建工具、创建版本、执行测试、管理凭证。
- 无权限角色看不到写操作；后端 403 显示为错误。
- Playwright 覆盖「登录 → 知识库上传/发布」与「登录 → 工具创建/测试」主路径。
