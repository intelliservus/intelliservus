# Design

## Context

- `agent.reply_drafts` 已有 `workspace_id`、`state`、`conversation_id`、`created_at`，但没有工作空间级列表端点与对应索引。
- `0032` 已提供 cursor 编解码；接管、离线、审批、Run 列表端点已存在，可直接复用。
- 事实源明确人工客服使用 Chatwoot 原生工作台，控制台不重写会话 UI。

## Goals / Non-Goals

**Goals:**

- 用现有数据拼出一个主管可用的待办中心，不做 UUID 输入。
- 只新增一个只读列表端点，避免新增业务写路径。

**Non-Goals:**

- 不做会话消息流、回复编辑器或客户 360 视图。
- 不聚合跨工作空间待办。
- 不自动刷新或实时推送（首版手动刷新/切换触发）。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 草稿列表 | 前端遍历会话 / 新端点 | **新端点** | 避免 N+1 与越权风险 |
| 分页 | offset / cursor | **cursor** | 与 `0032` 和事实源 §12.1 一致 |
| 聚合方式 | 后端聚合端点 / 前端并行 | **前端并行** | 复用现有四个列表端点，首版最小改动 |
| Chatwoot 链接 | 前端硬编码 / 可配置 | **`VITE_CHATWOOT_BASE_URL` + workspace account** | 不同环境地址不同；缺失时降级 |
| 操作入口 | 跳转协作页 / 待办中心内联 | **内联处理** | 主管不离开队列 |

### 新端点

```text
GET /api/v1/workspaces/{workspace_id}/reply-drafts
  ?state=pending&limit=20&cursor=<base64url>
-> { data: { items: ReplyDraft[], next_cursor: string | null }, meta }
```

- 权限：`run:read`；工作空间 404 与跨租户行为复用现有 service 模式。
- 排序：`created_at DESC, id DESC`；cursor 复用 `common/cursor.py`。
- 迁移：新增 `agent.reply_drafts (workspace_id, state, created_at DESC, id DESC)` 索引。
- OpenAPI 增加查询参数与 `ReplyDraftPage` schema。

### 待办中心

```text
/queues
  tabs: 接管 | A1 草稿 | 离线留言 | 工具审批 | 失败 Run
  left: 队列列表（数量、时间、状态、首行摘要）
  right: 选中项详情 + 操作
```

- 数量：接管/离线/审批/失败 Run 用现有列表；草稿用新端点 `state=pending`。
- 失败 Run 复用 `GET /workspaces/{id}/agent-runs?state=failed`，链接到 Run 详情。
- Chatwoot 链接：`${VITE_CHATWOOT_BASE_URL}/app/accounts/${accountId}/conversations/${conversationId}`；account 来自当前渠道映射；缺失时不渲染链接。

## Risks / Trade-offs

- **前端聚合请求多**：首版可接受；M6 可换聚合端点。
- **草稿内容敏感**：列表只展示必要摘要，完整文本在详情区；不写日志。
- **Chatwoot 路径随版本变化**：深链作为辅助，复制 ID 始终可用。
- **队列实时性**：首版手动刷新；实时推送另立 change。
