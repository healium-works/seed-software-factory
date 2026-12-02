"""Per-model token pricing (USD per 1M tokens) for cost accounting."""

from __future__ import annotations

# (input_usd_per_1m, output_usd_per_1m)
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-20250514": (3.00, 15.00),
    "claude-3-7-sonnet-20250219": (3.00, 15.00),
    "claude-3-5-sonnet-20241022": (3.00, 15.00),
    "claude-3-5-haiku-20241022": (0.80, 4.00),
}

DEFAULT_PRICING_PER_1M: tuple[float, float] = (3.00, 15.00)


def calculate_cost_usd(
    model: str, input_tokens: int, output_tokens: int
) -> float:
    price_in, price_out = MODEL_PRICING_PER_1M.get(model, DEFAULT_PRICING_PER_1M)
    cost = (input_tokens / 1_000_000.0) * price_in + (
        output_tokens / 1_000_000.0
    ) * price_out
    return round(cost, 6)
