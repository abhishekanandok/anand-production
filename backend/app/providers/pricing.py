"""Approximate per-token cost estimation for supported AI models."""

# Price per 1M tokens in USD: (input_per_million, output_per_million)
MODEL_PRICING_USD_PER_M: dict[str, tuple[float, float]] = {
    "gemini-4-carbon": (1.25, 10.00),
    "gemini-3.8-flash": (0.15, 0.60),
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "mock-model-v1": (0.0, 0.0),
}

DEFAULT_TEXT_PRICING = (0.50, 1.50)


def estimate_text_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate USD cost for a text/structured generation call."""
    in_rate, out_rate = MODEL_PRICING_USD_PER_M.get(model.lower(), DEFAULT_TEXT_PRICING)
    cost = (max(0, input_tokens) / 1_000_000) * in_rate + (
        max(0, output_tokens) / 1_000_000
    ) * out_rate
    return round(cost, 6)
