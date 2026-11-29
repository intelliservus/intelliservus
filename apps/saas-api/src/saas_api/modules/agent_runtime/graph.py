from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph

from ..model_gateway.providers import ToolCall, ToolResult, ToolSpec
from .context import HistoryMessage, assemble_context
from .model import ModelClient, ModelRequest, ModelUnavailable

MAX_TOOL_ROUNDS = 3


@dataclass(frozen=True)
class ToolTurn:
    content: dict[str, Any]
    summary: dict[str, Any]


class ToolRunner(Protocol):
    async def run(self, call: ToolCall) -> ToolTurn: ...


class RuntimeState(TypedDict, total=False):
    instructions: str
    sop: str | None
    model: dict[str, Any]
    fallback_model: str
    history: list[HistoryMessage]
    sources: list[dict[str, Any]]
    tools: list[ToolSpec]
    tool_runner: ToolRunner
    tool_results: list[ToolResult]
    tool_summaries: list[dict[str, Any]]
    pending_calls: list[ToolCall]
    tool_rounds: int
    system: str
    prompt: str
    truncated: bool
    truncated_messages: int
    sources_used: int
    tool_results_used: int
    tool_results_truncated: int
    output_draft: str | None
    error_code: str | None
    model_name: str
    input_tokens: int
    output_tokens: int


def build_graph(
    client: ModelClient,
    *,
    max_tool_rounds: int = MAX_TOOL_ROUNDS,
) -> Any:
    graph = StateGraph(RuntimeState)
    graph.add_node("prepare", _prepare)
    graph.add_node("decide", _decide(client, max_tool_rounds))
    graph.add_node("tools", _tools())
    graph.add_node("finalize", _finalize)
    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "decide")
    graph.add_conditional_edges(
        "decide",
        _next_step,
        {"tools": "tools", "finalize": "finalize"},
    )
    graph.add_edge("tools", "decide")
    graph.add_edge("finalize", END)
    return graph.compile()


def _prepare(state: RuntimeState) -> dict[str, Any]:
    context = assemble_context(
        instructions=state.get("instructions", ""),
        sop=state.get("sop"),
        history=state.get("history", []),
        sources=state.get("sources", []),
        tool_results=[],
    )
    return {
        "system": context.system,
        "prompt": context.prompt,
        "truncated": context.truncated,
        "truncated_messages": context.truncated_messages,
        "sources_used": context.sources_used,
        "tool_results": [],
        "tool_summaries": [],
        "pending_calls": [],
        "tool_rounds": 0,
        "input_tokens": 0,
        "output_tokens": 0,
    }


def _decide(client: ModelClient, max_tool_rounds: int) -> Any:
    async def node(state: RuntimeState) -> dict[str, Any]:
        model = state.get("model") or {}
        rounds = int(state.get("tool_rounds", 0))
        tools = state.get("tools") or []
        allow_tools = bool(tools) and rounds < max_tool_rounds
        request = ModelRequest(
            system=state.get("system", ""),
            prompt=state.get("prompt", ""),
            model=str(model.get("name") or state.get("fallback_model") or ""),
            temperature=float(model.get("temperature", 0.2)),
            max_tokens=int(model.get("max_tokens", 1024)),
            tools=tools if allow_tools else None,
            tool_results=state.get("tool_results") or None,
        )
        try:
            result = await client.complete(request)
        except ModelUnavailable:
            return {"output_draft": None, "error_code": "MODEL_UNAVAILABLE"}
        return {
            "output_draft": result.text or None,
            "model_name": result.model,
            "input_tokens": int(state.get("input_tokens", 0)) + result.input_tokens,
            "output_tokens": int(state.get("output_tokens", 0)) + result.output_tokens,
            "pending_calls": list(result.tool_calls),
            "error_code": None,
        }

    return node


def _next_step(state: RuntimeState) -> str:
    if state.get("error_code"):
        return "finalize"
    if state.get("pending_calls") and state.get("tool_runner") is not None:
        return "tools"
    return "finalize"


def _tools() -> Any:
    async def node(state: RuntimeState) -> dict[str, Any]:
        runner = state.get("tool_runner")
        if runner is None:
            return {"pending_calls": []}
        results: list[ToolResult] = []
        summaries: list[dict[str, Any]] = list(state.get("tool_summaries", []))
        for call in state.get("pending_calls", []):
            turn = await runner.run(call)
            results.append(
                ToolResult(
                    tool_call_id=call.id,
                    name=call.name,
                    arguments=call.arguments,
                    content=json.dumps(turn.content, ensure_ascii=False),
                )
            )
            summaries.append({**turn.summary, "name": call.name})
        if results:
            # 只保留最近一轮结果；有界循环下足够，避免上下文无界增长。
            context = assemble_context(
                instructions=state.get("instructions", ""),
                sop=state.get("sop"),
                history=state.get("history", []),
                sources=state.get("sources", []),
                tool_results=[
                    {"name": result.name, "content": result.content} for result in results
                ],
            )
        else:
            context = None
        update: dict[str, Any] = {
            "tool_results": results,
            "tool_summaries": summaries,
            "pending_calls": [],
            "tool_rounds": int(state.get("tool_rounds", 0)) + 1,
        }
        if context is not None:
            update.update(
                {
                    "prompt": context.prompt,
                    "truncated": bool(state.get("truncated")) or context.truncated,
                    "truncated_messages": int(state.get("truncated_messages", 0))
                    + context.truncated_messages,
                    "tool_results_used": context.tool_results_used,
                    "tool_results_truncated": context.tool_results_truncated,
                }
            )
        return update

    return node


def _finalize(state: RuntimeState) -> dict[str, Any]:
    return {}
