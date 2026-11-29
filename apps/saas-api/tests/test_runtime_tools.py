from __future__ import annotations

import json
from typing import Any

from saas_api.modules.agent_runtime.graph import ToolTurn, build_graph
from saas_api.modules.model_gateway.providers import (
    ChatResult,
    ToolCall,
    ToolSpec,
)

TOOL = ToolSpec(
    name="lookup_order",
    description="查询订单",
    input_schema={"type": "object", "properties": {"order_id": {"type": "string"}}},
)


class ScriptedModel:
    def __init__(self, script: list[ChatResult]) -> None:
        self.script = list(script)
        self.requests: list[Any] = []

    async def complete(self, request: Any) -> ChatResult:
        self.requests.append(request)
        return self.script.pop(0)


class FakeRunner:
    def __init__(self, content: dict[str, Any] | None = None) -> None:
        self.content = content if content is not None else {"status": "shipped"}
        self.calls: list[ToolCall] = []

    async def run(self, call: ToolCall) -> ToolTurn:
        self.calls.append(call)
        return ToolTurn(
            content=self.content,
            summary={"executionId": f"exec-{len(self.calls)}", "state": "SUCCEEDED"},
        )


def _tool_call(call_id: str = "call-1") -> ChatResult:
    return ChatResult(
        text="",
        model="fake",
        input_tokens=10,
        output_tokens=5,
        tool_calls=(
            ToolCall(id=call_id, name="lookup_order", arguments={"order_id": "A1"}),
        ),
        stop_reason="tool_use",
    )


def _text(text: str = "订单已发货") -> ChatResult:
    return ChatResult(
        text=text, model="fake", input_tokens=8, output_tokens=4, stop_reason="end_turn"
    )


async def _invoke(model: ScriptedModel, runner: FakeRunner) -> Any:
    graph = build_graph(model)
    return await graph.ainvoke(
        {
            "instructions": "你是客服",
            "sop": None,
            "model": {"name": "fake"},
            "fallback_model": "fake",
            "history": [],
            "sources": [],
            "tools": [TOOL],
            "tool_runner": runner,
        }
    )


async def test_single_tool_round_is_injected_and_then_answered() -> None:
    model = ScriptedModel([_tool_call(), _text()])
    runner = FakeRunner()

    result = await _invoke(model, runner)

    assert result["output_draft"] == "订单已发货"
    assert result["error_code"] is None
    assert len(runner.calls) == 1
    assert len(result["tool_summaries"]) == 1
    assert result["tool_summaries"][0]["name"] == "lookup_order"
    assert "<tool_results>" in result["prompt"]
    assert '"status": "shipped"' in result["prompt"]
    assert "<customer_messages>" in result["prompt"]
    assert model.requests[0].tools == [TOOL]
    assert model.requests[1].tool_results is not None
    assert model.requests[1].tool_results[0].content == json.dumps({"status": "shipped"})
    assert result["input_tokens"] == 18
    assert result["output_tokens"] == 9


async def test_multiple_rounds_stay_bounded() -> None:
    model = ScriptedModel([_tool_call("a"), _tool_call("b"), _text()])
    runner = FakeRunner()

    result = await _invoke(model, runner)

    assert len(runner.calls) == 2
    assert result["tool_rounds"] == 2
    assert len(result["tool_summaries"]) == 2
    assert result["output_draft"] == "订单已发货"


async def test_tool_loop_stops_after_three_rounds() -> None:
    model = ScriptedModel(
        [_tool_call("a"), _tool_call("b"), _tool_call("c"), _text("先这样")]
    )
    runner = FakeRunner()

    result = await _invoke(model, runner)

    assert len(runner.calls) == 3
    assert model.requests[3].tools is None
    assert result["output_draft"] == "先这样"


async def test_tool_error_is_injected_without_fabrication() -> None:
    model = ScriptedModel([_tool_call(), _text()])
    runner = FakeRunner(content={"error": "TOOL_TIMEOUT_UNKNOWN", "reviewStatus": "pending"})

    result = await _invoke(model, runner)

    assert "<tool_results>" in result["prompt"]
    assert "TOOL_TIMEOUT_UNKNOWN" in result["prompt"]
    assert result["tool_summaries"][0]["state"] == "SUCCEEDED"


async def test_tool_results_are_truncated_by_budget() -> None:
    model = ScriptedModel([_tool_call(), _text()])
    runner = FakeRunner(content={"blob": "x" * 20_000})

    result = await _invoke(model, runner)

    assert result["tool_results_used"] == 1
    assert result["truncated"] is True
    assert "已截断" in result["prompt"]
