# Design

## Context

- `0025` 已建立 `ApiProvider`、页面状态组件、确认对话框、Query hooks 与租户/工作空间/成员页面。
- 渠道 API：`GET/POST /workspaces/{id}/channels`、`PATCH /channels/{id}`；列表返回 `{mapping, channels}`；创建支持 `register` 与 `provision`。
- Agent API：`GET/POST /workspaces/{id}/agents`、`GET/PATCH /agents/{id}`、`GET/POST /agents/{id}/versions`、`POST /agents/{id}/publish|rollback`。
- Agent 草稿可编辑字段：instructions、sop、model、autonomy、handoff_policy、status。后端 DTO 还支持知识库版本与工具绑定，但 OpenAPI 未暴露。
- 渠道与 Agent 列表均为完整数组，无 cursor。

## Goals / Non-Goals

**Goals:**

- 交付可用的渠道与 Agent 页面，让 M1 配置流程可从页面验证。
- 复用 `0025` 的页面模式，不新增设计体系。
- 保持纯前端变更。

**Non-Goals:**

- Agent 的知识库/工具绑定（契约未暴露）。
- Run、Trace、评测、渠道删除。
- cursor 分页与实时刷新。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 工作空间上下文 | 每页各自选择 / 共享选择器 | **共享 `WorkspacePicker`** | 渠道与 Agent 都需要；避免重复逻辑 |
| 渠道创建方式 | 仅 register / 仅 provision / 两者 | **两者** | register 立即可用；provision 覆盖自动开通 |
| 渠道编辑 | 单独页面 / 行内编辑 | **行内抽屉式表单（Card）** | 字段少；减少路由与页面数量 |
| Agent 编辑范围 | 全部字段 / 基础字段 | **基础字段** | 知识库/工具绑定契约缺失；先交付可发布的最小闭环 |
| 版本操作 | 自动发布 / 显式创建+发布 | **显式创建、发布、回滚** | 与后端模型一致；发布/回滚需确认 |
| Agent 状态 | 删除 / 归档 | **归档**（后端只支持 archived） | 不伪造不存在的删除能力 |
| 数据获取 | 每页自建 / 共享 hooks | **按模块 hooks** | 与 `0025` 一致 |

### 页面结构

```text
/channels
  +-- WorkspacePicker
  +-- 映射状态卡片（status / failedStep / lastError）
  +-- 渠道列表（displayName / status / defaultAgent）
  +-- 创建渠道（register | provision）
  +-- 编辑渠道（显示名 / 状态 / 默认 Agent）
/agents
  +-- WorkspacePicker
  +-- Agent 列表（name / status / activeVersion）
  +-- 创建 Agent
  +-- /agents/{id}
        +-- 草稿编辑（instructions / sop / model / autonomy / handoff）
        +-- 版本历史（创建版本 / 发布 / 回滚）
```

### 数据与状态

- 查询 key：`['channels', workspaceId]`、`['agents', workspaceId]`、`['agent', agentId]`、`['agent-versions', agentId]`。
- mutation 成功后失效对应 key；失败保留表单输入。
- 渠道绑定 Agent 的下拉数据来自同工作空间 Agent 列表，只列出 `activeVersionId` 非空的 Agent。
- 发布/回滚使用确认对话框；取消不发请求。

## Risks / Trade-offs

- **provision 依赖 Chatwoot 配置** → 503 时显示依赖错误，不把渠道显示为已创建。
- **Agent 基础字段无法绑定知识/工具** → 页面明确不展示该入口；契约补齐后单独变更。
- **列表无分页** → 与 `0025` 一致，保留数据源替换边界。
- **发布失败后状态不确定** → 以服务端返回的 Agent/Version 为准，刷新查询。

## Migration Plan

- 无数据迁移；用真实页面替换 `/channels`、`/agents` 占位路由。
- 回滚：恢复占位路由即可。

## Open Questions

- 无阻塞性问题；渠道 provision 的账户选择若有更细策略，可后续在表单中扩展。
