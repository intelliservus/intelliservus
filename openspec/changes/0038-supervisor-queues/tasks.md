# Tasks

## 1. 后端草稿列表

- [ ] 1.1 新增迁移：`agent.reply_drafts (workspace_id, state, created_at DESC, id DESC)` 索引。
- [ ] 1.2 在 `agent_runtime` repository 增加按工作空间与状态的分页查询，复用 `common/cursor.py`。
- [ ] 1.3 增加 service/router：`GET /workspaces/{workspace_id}/reply-drafts`，校验 `run:read`、工作空间归属与非法 cursor。
- [ ] 1.4 更新 OpenAPI（查询参数、`ReplyDraftPage`）并生成 `schema.d.ts`。
- [ ] 1.5 新增 `tests/test_reply_draft_query.py`：状态过滤、cursor 翻页、空结果、跨租户拒绝。

## 2. 前端数据层

- [ ] 2.1 新增草稿列表 API 与 `useWorkspaceDrafts` hook；失败 Run 复用 `useWorkspaceRuns`。
- [ ] 2.2 增加 Chatwoot 深链工具：读取 `VITE_CHATWOOT_BASE_URL` 与当前渠道 account；缺失时返回空。

## 3. 待办中心

- [ ] 3.1 新增 `/queues` 页面与导航入口；按 `0037` 的全局范围加载。
- [ ] 3.2 实现队列标签：接管、A1 草稿、离线留言、工具审批、失败 Run，并显示数量。
- [ ] 3.3 实现 A1 草稿队列：列表、详情、编辑后确认发送、填写原因拒绝。
- [ ] 3.4 实现接管队列：详情、Chatwoot 深链或复制会话 ID、手动创建接管入口。
- [ ] 3.5 实现离线留言队列：认领、关闭。
- [ ] 3.6 实现工具审批队列：风险等级、批准、拒绝。
- [ ] 3.7 实现失败 Run 队列：状态、时间、跳转 Run 详情。
- [ ] 3.8 空态、局部错误与权限隐藏；任一队列失败不阻塞其他队列。

## 4. 验收

- [ ] 4.1 组件测试：队列切换、草稿确认/拒绝、审批、离线、空态与局部错误。
- [ ] 4.2 Playwright：登录 → 待办中心 → 处理一条草稿与一条审批。
- [ ] 4.3 更新事实源 §19 控制台说明；`openspec validate --strict` 通过。
- [ ] 4.4 全量回归：`pnpm lint`、`pnpm typecheck`、`pnpm test`、`pnpm --filter web-console e2e`、`uv run pytest`。

## Workflow follow-up

- 归档后把 `agent-runtime` 与 `web-console` 增量合并到主规格。
- 实时队列与跨工作空间聚合另立 change。
