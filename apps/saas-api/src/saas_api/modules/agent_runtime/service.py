from __future__ import annotations

import asyncio
from typing import Any

from psycopg_pool import AsyncConnectionPool

from ...common.config import Settings
from ...common.cursor import decode_cursor, encode_cursor
from ...common.errors import AppError
from ...common.logging import JsonLogger
from ...database.transaction import tenant_context
from ..agent_management.repositories import AgentsRepository, AgentVersionsRepository
from ..auth.principal import AuthenticatedUser
from ..handoff.service import HandoffService
from ..knowledge.retrieval import RetrievalService
from ..model_gateway.gateway import ModelGateway
from ..model_gateway.usage import UsageContext
from ..model_gateway.usage import list_for_run as list_usage_for_run
from ..support_adapter.repositories import MessagesRepository, OutboxEvent
from ..support_adapter.service import ProcessingError
from ..tenant.repositories import WorkspacesRepository
from ..tooling.executor import ToolExecutor
from ..tooling.repositories import ExecutionsRepository
from .context import load_history
from .delivery import DraftService
from .drafts import ReplyDraftsRepository
from .graph import build_graph
from .model import ModelClient, ModelRequest, ModelResult
from .repositories import AgentRunsRepository, StaleRunWrite
from .tooling import RuntimeToolRunner, load_runtime_tools, tool_executor_for


def _iso(value: Any) -> str | None:
    return None if value is None else value.isoformat()


class AgentRunService:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        settings: Settings,
        logger: JsonLogger,
        *,
        model_client: ModelClient | None = None,
        retrieval_service: RetrievalService | None = None,
        gateway: ModelGateway | None = None,
        tool_executor: ToolExecutor | None = None,
        draft_service: DraftService | None = None,
        handoff_service: HandoffService | None = None,
    ) -> None:
        self._pool = pool
        self._settings = settings
        self._logger = logger
        self._model_client = model_client
        self._retrieval = retrieval_service
        self._gateway = gateway
        self._tool_executor = tool_executor
        self._draft_service = draft_service
        self._handoff_service = handoff_service
        from ..audit.service import AuditService

        self._audit = AuditService(pool, logger)

    async def handle_requested(self, event: OutboxEvent) -> str:
        payload = event.payload
        tenant_id = event.tenant_id or str(payload.get("tenant_id") or "")
        workspace_id = event.workspace_id or str(payload.get("workspace_id") or "")
        conversation_id = payload.get("conversation_id")
        message_id = payload.get("message_id")
        agent_id = payload.get("agent_id")
        if not tenant_id or not conversation_id or not message_id or not agent_id:
            raise ProcessingError("agent.run.requested payload is incomplete", permanent=True)

        async with tenant_context(self._pool, tenant_id) as conn:
            agent = await AgentsRepository(conn).find_by_id(str(agent_id))
            if (
                agent is None
                or agent.status != "active"
                or agent.active_version_id is None
            ):
                self._logger.info(
                    "AGENT_RUN_SKIPPED",
                    "agent has no active version",
                    None,
                    agent_id=str(agent_id),
                )
                return "skipped"
            version = await AgentVersionsRepository(conn).find_by_id(agent.active_version_id)
            if version is None:
                raise ProcessingError("agent version not found", permanent=True)
            run_id = await AgentRunsRepository(conn).create_if_absent(
                tenant_id=tenant_id,
                workspace_id=workspace_id or agent.workspace_id,
                conversation_id=str(conversation_id),
                channel_id=_optional_str(payload.get("channel_id")),
                input_message_id=str(message_id),
                agent_id=agent.id,
                agent_version_id=version.id,
                trace_id=event.trace_id,
            )

        if run_id is None:
            # 唯一约束也承担崩溃恢复：终态才跳过，未完成则继续执行。
            async with tenant_context(self._pool, tenant_id) as conn:
                existing = await AgentRunsRepository(conn).find_by_input(
                    str(message_id), version.id
                )
            if existing is None or existing.state != "queued":
                self._logger.info(
                    "AGENT_RUN_DUPLICATE",
                    "run already exists for this message and version",
                    None,
                    message_id=str(message_id),
                    agent_version_id=version.id,
                )
                return "skipped"
            run_id = existing.id

        async with tenant_context(self._pool, tenant_id) as conn:
            repo = AgentRunsRepository(conn)
            token = await repo.claim(run_id, worker_id="saas-worker")
            if token is None:
                self._logger.info(
                    "AGENT_RUN_SKIPPED",
                    "run could not be claimed",
                    None,
                    run_id=run_id,
                )
                return "skipped"
            history = await load_history(conn, str(conversation_id))
            runtime_tools = await load_runtime_tools(conn, version.snapshot)
        heartbeat = asyncio.create_task(
            self._heartbeat(tenant_id, run_id, token)
        )

        snapshot = version.snapshot
        sources: list[dict[str, Any]] = []
        retrieval_meta: dict[str, Any] = {}
        kb_version_id = snapshot.get("knowledge_base_version_id")
        query = next(
            (message.content for message in reversed(history) if message.direction == "inbound"),
            None,
        )
        if kb_version_id and query:
            retrieved = await self._retrieval_for().retrieve(
                tenant_id=tenant_id,
                workspace_id=workspace_id or agent.workspace_id,
                knowledge_base_version_id=str(kb_version_id),
                query=query,
            )
            sources = [citation.to_dict() for citation in retrieved.citations]
            retrieval_meta = retrieved.meta

        usage = UsageContext(
            tenant_id=tenant_id,
            workspace_id=workspace_id or agent.workspace_id,
            agent_run_id=run_id,
            agent_id=agent.id,
            agent_version_id=version.id,
            conversation_id=str(conversation_id),
        )
        client = self._client_for(usage)
        runner = None
        if runtime_tools:
            runner = RuntimeToolRunner(
                tool_executor_for(
                    self._pool, self._settings, self._logger, self._tool_executor
                ),
                tenant_id=tenant_id,
                workspace_id=workspace_id or agent.workspace_id,
                agent_version_id=version.id,
                autonomy=str(snapshot.get("autonomy") or "A0"),
                agent_run_id=run_id,
                conversation_id=str(conversation_id),
                trace_id=event.trace_id,
                tools=runtime_tools,
            )
        try:
            result = await build_graph(client).ainvoke(
                {
                    "instructions": str(snapshot.get("instructions") or ""),
                    "sop": snapshot.get("sop"),
                    "model": snapshot.get("model") or {},
                    "fallback_model": self._settings.model_name,
                    "history": history,
                    "sources": sources,
                    "tools": [tool.spec for tool in runtime_tools.values()],
                    "tool_runner": runner,
                }
            )
        finally:
            heartbeat.cancel()

        draft = result.get("output_draft")
        error_code = result.get("error_code")
        truncated = bool(result.get("truncated", False))
        truncated_messages = int(result.get("truncated_messages", 0))
        tool_summaries = list(result.get("tool_summaries") or [])

        try:
            async with tenant_context(self._pool, tenant_id) as conn:
                repo = AgentRunsRepository(conn)
                await repo.set_tool_calls(run_id, tool_summaries, token=token)
                if error_code or not draft:
                    await repo.mark_failed(
                        run_id,
                        error_code=str(error_code or "MODEL_UNAVAILABLE"),
                        context_truncated=truncated,
                        truncated_messages=truncated_messages,
                        citations=sources,
                        retrieval=retrieval_meta,
                        token=token,
                    )
                    outcome = "failed"
                else:
                    await repo.mark_succeeded(
                        run_id,
                        output_draft=str(draft),
                        model=_optional_str(result.get("model_name")),
                        input_tokens=int(result.get("input_tokens", 0)),
                        output_tokens=int(result.get("output_tokens", 0)),
                        context_truncated=truncated,
                        truncated_messages=truncated_messages,
                        citations=sources,
                        retrieval=retrieval_meta,
                        token=token,
                    )
                    outcome = "succeeded"
        except StaleRunWrite:
            self._logger.warn(
                "RUN_STALE_WRITE",
                "run was taken over or cancelled",
                run_id=run_id,
            )
            return "stale"

        autonomy = str(snapshot.get("autonomy") or "A0")
        handoff_reason = _handoff_reason(
            retrieval=retrieval_meta,
            tool_summaries=tool_summaries,
            history=history,
            has_knowledge=bool(snapshot.get("knowledge_base_version_id")),
        )
        if autonomy in {"A1", "A2"} and handoff_reason is not None:
            try:
                await self._handoffs().request_handoff(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id or agent.workspace_id,
                    conversation_id=str(conversation_id),
                    reason=handoff_reason,
                    summary={
                        "reason": handoff_reason,
                        "draft": None if draft is None else str(draft)[:500],
                        "runId": run_id,
                    },
                )
                self._logger.info(
                    "AGENT_RUN_HANDOFF",
                    "run triggered handoff",
                    None,
                    run_id=run_id,
                    reason=handoff_reason,
                )
            except AppError as exc:
                self._logger.warn(
                    "HANDOFF_REQUEST_FAILED",
                    exc.message,
                    run_id=run_id,
                    error_code=exc.code,
                )
            draft = None
        if outcome == "succeeded" and draft and autonomy in {"A1", "A2"}:
            try:
                await self._drafts().handle_run_success(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id or agent.workspace_id,
                    conversation_id=str(conversation_id),
                    run_id=run_id,
                    content=str(draft),
                    autonomy=autonomy,
                    summary=f"run={run_id} model={result.get('model_name') or ''}",
                )
            except AppError as exc:
                self._logger.warn(
                    "DRAFT_PIPELINE_FAILED",
                    exc.message,
                    run_id=run_id,
                    error_code=exc.code,
                )

        self._logger.info(
            "AGENT_RUN_COMPLETED",
            "agent run finished",
            None,
            run_id=run_id,
            agent_version_id=version.id,
            outcome=outcome,
        )
        return outcome

    async def get_run(
        self, principal: AuthenticatedUser, run_id: str
    ) -> dict[str, Any]:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            run = await AgentRunsRepository(conn).find_by_id(run_id)
        if run is None:
            raise AppError(404, "RESOURCE_NOT_FOUND", "agent run not found")
        return run.to_dict()

    async def list_runs(
        self,
        principal: AuthenticatedUser,
        workspace_id: str,
        *,
        limit: int,
        cursor: str | None,
        conversation_id: str | None,
        state: str | None,
    ) -> dict[str, Any]:
        if limit < 1 or limit > 100:
            raise AppError(400, "PARAM_INVALID", "limit must be between 1 and 100")
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            workspace = await WorkspacesRepository(conn).find_by_id(workspace_id)
            if workspace is None:
                raise AppError(404, "RESOURCE_NOT_FOUND", "workspace not found")
            rows = await AgentRunsRepository(conn).list_for_workspace(
                workspace_id=workspace_id,
                limit=limit,
                cursor=decode_cursor(cursor) if cursor else None,
                conversation_id=conversation_id,
                state=state,
            )
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            next_cursor = encode_cursor(items[-1].created_at, items[-1].id)
        return {
            "items": [run.summary_dict() for run in items],
            "next_cursor": next_cursor,
        }

    async def get_run_trace(
        self, principal: AuthenticatedUser, run_id: str
    ) -> dict[str, Any]:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            run = await AgentRunsRepository(conn).find_by_id(run_id)
            if run is None:
                raise AppError(404, "RESOURCE_NOT_FOUND", "agent run not found")
            inbound = await MessagesRepository(conn).find_trace(
                run.input_message_id, run.tenant_id
            )
            usage = await list_usage_for_run(conn, run.id)
            tools = await ExecutionsRepository(conn).list_trace_for_run(run.id)
            draft = await ReplyDraftsRepository(conn).find_by_run(run.id)

        webhook = None
        message = None
        processing: list[dict[str, Any]] = []
        conversation = None
        if inbound is not None:
            message = {
                "id": str(inbound.message["id"]),
                "externalId": inbound.message["external_id"],
                "direction": inbound.message["direction"],
                "conversationId": str(inbound.message["conversation_id"]),
                "createdAt": _iso(inbound.message["created_at"]),
            }
            processing = [
                {
                    "id": str(row["id"]),
                    "type": row["processing_type"],
                    "status": row["status"],
                    "createdAt": _iso(row["created_at"]),
                }
                for row in inbound.processing
            ]
            if inbound.conversation is not None:
                conversation = {
                    "id": str(inbound.conversation["id"]),
                    "stateVersion": int(inbound.conversation["state_version"]),
                    "aiStatus": inbound.conversation["ai_status"],
                    "handoffStatus": inbound.conversation["handoff_status"],
                }
            if inbound.delivery is not None:
                webhook = {
                    "deliveryId": str(inbound.delivery["id"]),
                    "eventType": inbound.delivery["event_type"],
                    "receivedAt": _iso(inbound.delivery["received_at"]),
                    "degraded": bool(inbound.delivery["degraded"]),
                }
                if inbound.support_event is not None:
                    webhook.update(
                        {
                            "supportEventId": str(inbound.support_event["id"]),
                            "supportEventType": inbound.support_event["event_type"],
                            "supportEventStatus": inbound.support_event["status"],
                            "supportEventAt": _iso(
                                inbound.support_event["provider_created_at"]
                            ),
                        }
                    )

        return {
            "runId": run.id,
            "traceId": run.trace_id,
            "webhook": webhook,
            "message": message,
            "processing": processing,
            "conversation": conversation,
            "run": {
                "state": run.state,
                "agentVersionId": run.agent_version_id,
                "model": run.model,
                "inputTokens": run.input_tokens,
                "outputTokens": run.output_tokens,
                "startedAt": _iso(run.started_at),
                "finishedAt": _iso(run.finished_at),
            },
            "modelCalls": [
                {
                    "id": row["id"],
                    "provider": row["provider"],
                    "model": row["model"],
                    "usageType": row["usage_type"],
                    "quantity": row["quantity"],
                    "latencyMs": row["latency_ms"],
                    "occurredAt": _iso(row["occurred_at"]),
                }
                for row in usage
            ],
            "retrieval": {
                "meta": run.retrieval,
                "citations": run.citations,
            },
            "tools": [
                {
                    "id": str(row["id"]),
                    "toolVersionId": str(row["tool_version_id"]),
                    "riskLevel": row["risk_level"],
                    "state": row["state"],
                    "denyCode": row["deny_code"],
                    "idempotencyKey": row["idempotency_key"],
                    "latencyMs": row["latency_ms"],
                    "createdAt": _iso(row["created_at"]),
                    "finishedAt": _iso(row["finished_at"]),
                }
                for row in tools
            ],
            "delivery": None
            if draft is None
            else {
                "draftId": draft.id,
                "state": draft.state,
                "sentAt": _iso(draft.sent_at),
                "outboundMessageId": draft.outbound_message_id,
            },
        }

    async def _heartbeat(self, tenant_id: str, run_id: str, token: int) -> None:
        while True:
            await asyncio.sleep(10)
            async with tenant_context(self._pool, tenant_id) as conn:
                renewed = await AgentRunsRepository(conn).renew_lease(run_id, token)
            if not renewed:
                return

    async def cancel_run(self, principal: AuthenticatedUser, run_id: str) -> None:
        scope = None if principal.scope == "platform" else principal.tenant_id
        if principal.scope == "tenant" and not principal.tenant_id:
            raise AppError(403, "AUTH_FORBIDDEN", "tenant context required")
        async with tenant_context(self._pool, scope) as conn:
            run = await AgentRunsRepository(conn).find_by_id(run_id)
            if run is None:
                raise AppError(404, "RESOURCE_NOT_FOUND", "agent run not found")
            cancelled = await AgentRunsRepository(conn).cancel(run.id)
        if not cancelled:
            raise AppError(409, "RESOURCE_CONFLICT", "run is already terminal")
        await self._audit.record(
            actor_type="user",
            actor_id=principal.user_id,
            action="run.cancel",
            resource_type="agent_run",
            decision="allow",
            tenant_id=run.tenant_id,
            details={"runId": run_id},
        )

    def _handoffs(self) -> HandoffService:
        if self._handoff_service is None:
            self._handoff_service = HandoffService(
                self._pool, self._settings, self._logger
            )
        return self._handoff_service

    def _drafts(self) -> DraftService:
        if self._draft_service is None:
            self._draft_service = DraftService(self._pool, self._settings, self._logger)
        return self._draft_service

    def _retrieval_for(self) -> RetrievalService:
        if self._retrieval is None:
            self._retrieval = RetrievalService(self._pool, self._settings)
        return self._retrieval

    def _client_for(self, usage: UsageContext) -> ModelClient:
        if self._model_client is not None:
            return self._model_client
        return _BoundChatClient(self._gateway_for(), usage)

    def _gateway_for(self) -> ModelGateway:
        if self._gateway is None:
            self._gateway = ModelGateway(self._pool, self._settings, self._logger)
        return self._gateway


class AgentRunHandler:
    """Worker 事件处理器：把 `agent.run.requested` 交给运行时服务。"""

    def __init__(self, service: AgentRunService) -> None:
        self._service = service

    async def handle(self, event: OutboxEvent) -> str:
        return await self._service.handle_requested(event)


HANDOFF_KEYWORDS = ("转人工", "人工客服", "找人工", "投诉")


def _handoff_reason(
    *,
    retrieval: dict[str, Any],
    tool_summaries: list[dict[str, Any]],
    history: list[Any],
    has_knowledge: bool,
) -> str | None:
    last_inbound = next(
        (message.content for message in reversed(history) if message.direction == "inbound"),
        "",
    )
    if any(keyword in last_inbound for keyword in HANDOFF_KEYWORDS):
        return "customer_request"
    codes = {str(item.get("denyCode")) for item in tool_summaries}
    if "IDENTITY_INSUFFICIENT" in codes:
        return "identity_insufficient"
    if "RISK_NOT_ALLOWED" in codes:
        return "high_risk"
    if has_knowledge and retrieval.get("empty") is True:
        return "no_evidence"
    failures = sum(1 for item in tool_summaries if item.get("state") == "FAILED")
    if failures >= 2:
        return "tool_failures"
    return None


def _optional_str(value: Any) -> str | None:
    return None if value is None else str(value)


class _BoundChatClient:
    """把网关绑定到一次 Run 的用量上下文，供图节点调用。"""

    def __init__(self, gateway: ModelGateway, usage: UsageContext) -> None:
        self._gateway = gateway
        self._usage = usage

    async def complete(self, request: ModelRequest) -> ModelResult:
        return await self._gateway.chat(request, self._usage)
