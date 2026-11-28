from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class PricingRates:
    input_per_1m: float = 0.0
    output_per_1m: float = 0.0
    embedding_per_1m: float = 0.0


EMPTY = PricingRates()


def load_pricing(raw: str) -> dict[str, PricingRates]:
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    pricing: dict[str, PricingRates] = {}
    for model, rates in data.items():
        if not isinstance(rates, dict):
            continue
        pricing[str(model)] = PricingRates(
            input_per_1m=float(rates.get("input_per_1m", 0) or 0),
            output_per_1m=float(rates.get("output_per_1m", 0) or 0),
            embedding_per_1m=float(rates.get("embedding_per_1m", 0) or 0),
        )
    return pricing


def unit_cost(
    pricing: dict[str, PricingRates], model: str, usage_type: str
) -> float:
    rates = pricing.get(model, EMPTY)
    if usage_type == "chat_input":
        return rates.input_per_1m / 1_000_000
    if usage_type == "chat_output":
        return rates.output_per_1m / 1_000_000
    return rates.embedding_per_1m / 1_000_000
