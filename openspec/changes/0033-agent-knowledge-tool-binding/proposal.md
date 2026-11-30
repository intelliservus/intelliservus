# Proposal

## Why

Agent 草稿后端已支持 `knowledge_base_version_id` 与 `tool_version_ids`，但 `UpdateAgentRequest` 契约未暴露这两个字段，Agent 页面也无法选择知识库版本或工具版本。结果：Agent 发布后无法绑定知识库与工具，运行时知识与工具能力无法从控制台配置。

## What Changes

- OpenAPI `UpdateAgentRequest` 增加 `knowledge_base_version_id`、`tool_version_ids`，重新生成类型。
- Agent 详情页增加“知识库版本”与“工具版本”绑定：
  - 选择工作空间内的知识库，再选择其已发布版本。
  - 从工作空间工具中选择一个或多个工具版本（不可变版本）。
- 展示当前绑定；保存写入草稿；创建版本/发布沿用现有流程。
- 校验错误显示在对应字段。

## Capabilities

### New Capabilities

（无。）

### Modified Capabilities

- `web-console`: Agent 页面增加知识库与工具绑定。
- `agent-management`: 更新 Agent 草稿的契约暴露知识库/工具绑定字段。

## Impact

- 代码：`apps/web-console/src/features/agents/`、`packages/api-contracts/openapi.yaml`。
- 接口：仅扩展既有 `PATCH /agents/{id}` 请求字段；不新增端点。
- 依赖：`0032-runtime-query-endpoints` 提供的 `GET /kb/{id}/versions` 与 `GET /tools/{id}/versions`。
- 数据：无后端数据模型变更。

## Out of Scope

- 知识库文档级选择（只绑定已发布的 KB 版本）。
- 工具参数/风险配置编辑（工具页负责）。
- 身份策略版本与评测报告绑定。
- Agent 版本差异对比。

## Acceptance

- Agent 详情可查看并选择知识库版本与工具版本。
- 保存后草稿保留绑定；创建版本后快照包含绑定。
- 非法或跨工作空间绑定被后端拒绝并显示错误。
- 无 `agent:manage` 只读展示，不可修改。
- Playwright 覆盖「Agent 绑定知识库/工具 → 保存 → 创建版本」。
