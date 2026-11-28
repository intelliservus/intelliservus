from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from .context import HistoryMessage, assemble_context
from .model import ModelClient, ModelRequest, ModelUnavailable


class RuntimeState(TypedDict, total=False):
    instructions: str
    sop: str | None
    model: dict[str, Any]
    fallback_model: str
    history: list[HistoryMessage]
    sources: list[dict[str, Any]]
    system: str
    prompt: str
    truncated: bool
    truncated_messages: int
    sources_used: int
    output_draft: str | None
    error_code: str | None
    model_name: str
    input_tokens: int
    output_tokens: int


def build_graph(client: ModelClient) -> Any:
    graph = StateGraph(RuntimeState)
    graph.add_node("prepare", _prepare)
    graph.add_node("generate", _generate(client))
    graph.add_node("finalize", _finalize)
    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "generate")
    graph.add_edge("generate", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()


def _prepare(state: RuntimeState) -> dict[str, Any]:
    context = assemble_context(
        instructions=state.get("instructions", ""),
        sop=state.get("sop"),
        history=state.get("history", []),
        sources=state.get("sources", []),
    )
    return {
        "system": context.system,
        "prompt": context.prompt,
        "truncated": context.truncated,
        "truncated_messages": context.truncated_messages,
        "sources_used": context.sources_used,
    }


def _generate(client: ModelClient) -> Any:
    async def node(state: RuntimeState) -> dict[str, Any]:
        model = state.get("model") or {}
        request = ModelRequest(
            system=state.get("system", ""),
            prompt=state.get("prompt", ""),
            model=str(model.get("name") or state.get("fallback_model") or ""),
            temperature=float(model.get("temperature", 0.2)),
            max_tokens=int(model.get("max_tokens", 1024)),
        )
        try:
            result = await client.complete(request)
        except ModelUnavailable:
            return {"output_draft": None, "error_code": "MODEL_UNAVAILABLE"}
        return {
            "output_draft": result.text,
            "model_name": result.model,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "error_code": None,
        }

    return node


def _finalize(state: RuntimeState) -> dict[str, Any]:
    return {}
