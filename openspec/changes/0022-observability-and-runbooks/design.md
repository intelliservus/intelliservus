# Design: 可观测与运维手册

## Context

`agent_runs` 保存 `trace_id`、`citations`、`retrieval`、`tool_calls`；`analytics.usage_ledger` 以 `agent_run_id` 关联模型调用；`tooling.tool_executions` 以 `agent_run_id` 关联工具执行；`agent.reply_drafts` 以 `agent_run_id` 关联发送。入站链路中，`outbox_events.payload` 记录了 `support_event_id` 与 `message_id`，可回溯到 `support.support_events` 与 `integration.webhook_deliveries`。

缺口是：没有一个读模型把这些段按 Run 聚合，且发送消息未写回 `reply_drafts`。

## Decisions

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 聚合位置 | 单条跨 schema SQL / 服务层组合 repository | **服务层组合，各模块只读自身表** | 遵守「跨模块只读通过对方 repository」 |
| 入站回溯 | 用 `support_events.payload` 反查 / 用 outbox payload | **outbox `agent.run.requested` 的 `payload.message_id` + `support_event_id`** | 该 payload 由本平台写入，字段稳定 |
| 发送段 | 只返回草稿 / 写回发送消息 ID | **增加 `reply_drafts.outbound_message_id`** | 可定位到 `support.messages`，满足链路完整性 |
| 缺失段 | 报错 / 返回 null 或空数组 | **返回 null 或空数组** | Trace 是排障视图，不应因历史数据缺失失败 |
| 响应形态 | 扁平列表 / 分段对象 | **分段对象** | 与控制台排障视图和 §13.1 模型一致 |
| 审计查询分页 | offset / cursor | **cursor + limit** | §12.1 禁止 offset；按 `(created_at, id)` 双向稳定 |
| 审计查询范围 | 平台全量 / 租户隔离 | **平台全量，租户仅本租户** | 沿用 RLS；平台管理员排障需要全量 |

## Interfaces

`GET /agent-runs/{id}/trace`（`run:read`）返回：

```json
{
  "runId": "...",
  "traceId": "...",
  "webhook": { "deliveryId": "...", "eventType": "...", "receivedAt": "...", "degraded": false, "supportEventId": "...", "supportEventStatus": "published" },
  "message": { "id": "...", "externalId": "...", "direction": "inbound", "conversationId": "...", "createdAt": "..." },
  "processing": [{ "id": "...", "type": "agent_run", "status": "completed", "createdAt": "..." }],
  "conversation": { "id": "...", "stateVersion": 3, "aiStatus": "ai_replied", "handoffStatus": "none" },
  "run": { "state": "...", "agentVersionId": "...", "model": "...", "inputTokens": 1, "outputTokens": 2, "startedAt": "...", "finishedAt": "..." },
  "modelCalls": [{ "id": 1, "provider": "anthropic", "model": "...", "usageType": "chat_input", "quantity": 10, "latencyMs": 100, "occurredAt": "..." }],
  "retrieval": { "meta": {}, "citations": [] },
  "tools": [{ "id": "...", "toolVersionId": "...", "riskLevel": "R1", "state": "SUCCEEDED", "idempotencyKey": "...", "latencyMs": 20, "createdAt": "..." }],
  "delivery": { "draftId": "...", "state": "sent", "sentAt": "...", "outboundMessageId": "..." }
}
```

## Failure Modes

- Run 不存在或跨租户：404，不泄露存在性。
- 入站段缺失（历史数据或直接调用）：`webhook`/`message`/`processing` 为 `null`/空数组。
- 发送未发生：`delivery` 为 `null`。
- RLS：所有查询在 `tenant_context` 内执行。
- 审计 cursor 非法或与当前排序不匹配：400 `PARAM_INVALID`。

## Audit Log Query

`GET /audit-logs?limit=50&cursor=...&action=...&decision=...&resourceType=...&actorId=...&from=...&to=...`

- 返回 `data: {items: [...], next_cursor: string|null}`。
- 排序 `created_at DESC, id DESC`；cursor 为 base64url 编码的 `{created_at, id}`。
- `audit:read` 权限；平台 scope 看全量，租户 scope 由 RLS 限定本租户。
- 不返回 `details` 中的敏感字段由写入侧保证；读取侧只投影固定列。

## Security Considerations

- 只返回标识、摘要与耗时，不返回消息正文、凭证或完整 URL。
- 继承 `run:read` 权限与租户隔离。
- Trace 读取不写库，不产生副作用。

## Alternatives Considered

- 直接把所有表 JOIN 成一条 SQL：实现短，但跨越多个模块边界，违反分层约定。
- 用 `support_events.payload->>'id'` 反查入站消息：依赖上游载荷字段，稳定性低于平台自写的 outbox payload。

## Rollout / Rollback

- 迁移只加列与索引，向后兼容；旧草稿 `outbound_message_id` 为空，Trace 返回 `delivery` 但不含消息 ID。
- 回滚：删除路由并回退迁移；不影响既有发送流程。
