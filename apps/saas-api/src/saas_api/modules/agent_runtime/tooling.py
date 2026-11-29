from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

from ..model_gateway.providers import ToolCall, ToolSpec
from ..tooling.executor import ToolCallOutcome, ToolExecutor
from ..tooling.repositories import (
    ToolRecord,
    ToolsRepository,
    ToolVersionRecord,
    ToolVersionsRepository,
)
from .graph import ToolTurn


@dataclass(frozen=True)
class RuntimeTool:
    name: str
    tool_version_id: str
    spec: ToolSpec


class RuntimeToolRunner:
    """把模型工具调用桥接到 ToolExecutor；失败只返回错误数据，不伪造结果。"""

    def __init__(
        self,
        executor: ToolExecutor,
        *,
        tenant_id: str,
        workspace_id: str,
        agent_version_id: str,
        autonomy: str,
        agent_run_id: str,
        conversation_id: str | None,
        trace_id: str | None,
        tools: dict[str, RuntimeTool],
    ) -> None:
        self._executor = executor
        self._tenant_id = tenant_id
        self._workspace_id = workspace_id
        self._agent_version_id = agent_version_id
        self._autonomy = autonomy
        self._agent_run_id = agent_run_id
        self._conversation_id = conversation_id
        self._trace_id = trace_id
        self._tools = tools

    async def run(self, call: ToolCall) -> ToolTurn:
        tool = self._tools.get(call.name)
        if tool is None:
            return ToolTurn(
                content={"error": "TOOL_NOT_BOUND"},
                summary={"state": "DENIED", "denyCode": "TOOL_NOT_BOUND"},
            )
        outcome = await self._executor.execute(
            tenant_id=self._tenant_id,
            workspace_id=self._workspace_id,
            agent_version_id=self._agent_version_id,
            autonomy=self._autonomy,
            tool_version_id=tool.tool_version_id,
            params=call.arguments,
            business_action_ref=f"agent_run:{self._agent_run_id}",
            agent_run_id=self._agent_run_id,
            conversation_id=self._conversation_id,
            trace_id=self._trace_id,
        )
        return ToolTurn(
            content=_content(outcome),
            summary=_summary(tool, outcome),
        )


def _content(outcome: ToolCallOutcome) -> dict[str, Any]:
    if outcome.success and outcome.result is not None:
        result = outcome.result.get("result")
        return result if isinstance(result, dict) else {}
    return {
        "error": outcome.error_code or "SYS_DEPENDENCY_UNAVAILABLE",
        "reviewStatus": outcome.review_status,
    }


def _summary(tool: RuntimeTool, outcome: ToolCallOutcome) -> dict[str, Any]:
    execution = outcome.execution
    if execution is None:
        return {
            "toolVersionId": tool.tool_version_id,
            "state": "DENIED",
            "denyCode": outcome.error_code,
        }
    return {**execution.summary(), "reviewStatus": execution.review_status}


async def load_runtime_tools(
    conn: AsyncConnection[Any], snapshot: dict[str, Any]
) -> dict[str, RuntimeTool]:
    """读取快照绑定的工具版本；同名工具只保留第一个，避免歧义。"""
    versions_repo = ToolVersionsRepository(conn)
    tools_repo = ToolsRepository(conn)
    tools: dict[str, RuntimeTool] = {}
    for version_id in snapshot.get("tool_version_ids") or []:
        version = await versions_repo.find_by_id(str(version_id))
        if version is None:
            continue
        tool = await tools_repo.find_by_id(version.tool_id)
        if tool is None or tool.status != "active" or tool.name in tools:
            continue
        tools[tool.name] = RuntimeTool(
            name=tool.name,
            tool_version_id=version.id,
            spec=_spec(tool, version),
        )
    return tools


def _spec(tool: ToolRecord, version: ToolVersionRecord) -> ToolSpec:
    return ToolSpec(
        name=tool.name,
        description=tool.description or f"调用 {tool.name}",
        input_schema=version.request_schema,
    )


def tool_executor_for(
    pool: AsyncConnectionPool,
    settings: Any,
    logger: Any,
    executor: ToolExecutor | None,
) -> ToolExecutor:
    return executor or ToolExecutor(pool, settings, logger)
