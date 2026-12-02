"""Structured JSON extraction and bounded Pydantic retry helper for agents."""

from __future__ import annotations

import json
import logging
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from factory.contracts.session import TokenUsage
from factory.llm.base import LLMClient

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


def extract_json_text(raw: str) -> str:
    """Extract a JSON object string from raw LLM output (handles markdown fences)."""
    stripped = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", stripped)
    candidate = fence.group(1).strip() if fence else stripped
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start != -1 and end != -1 and end >= start:
        return candidate[start : end + 1]
    return candidate


def sum_usage(usages: list[TokenUsage], default_model: str = "") -> TokenUsage:
    if not usages:
        return TokenUsage(model=default_model)
    return TokenUsage(
        model=usages[-1].model or default_model,
        input_tokens=sum(u.input_tokens for u in usages),
        output_tokens=sum(u.output_tokens for u in usages),
        cost_usd=round(sum(u.cost_usd for u in usages), 6),
    )


def complete_structured(
    llm: LLMClient,
    *,
    system: str,
    user: str,
    model: str,
    response_model: type[T],
    max_tokens: int = 4096,
    temperature: float = 0.0,
    max_retries: int = 2,
) -> tuple[T, TokenUsage]:
    """Call `llm.complete` and validate output against `response_model` with bounded retries."""
    usages: list[TokenUsage] = []
    prompt = user
    last_error: Exception | None = None

    for attempt in range(1, max_retries + 2):
        resp = llm.complete(
            system=system,
            user=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        usages.append(resp.usage)
        try:
            json_str = extract_json_text(resp.content)
            data = json.loads(json_str)
            parsed = response_model.model_validate(data)
            return parsed, sum_usage(usages, default_model=model)
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = exc
            logger.warning(
                "Structured output validation failed (attempt %d/%d) for %s: %s",
                attempt,
                max_retries + 1,
                response_model.__name__,
                exc,
            )
            prompt = (
                f"{user}\n\n"
                f"Your previous response failed JSON/schema validation with error:\n{exc}\n"
                "Return ONLY a single valid JSON object matching the required schema."
            )

    raise ValueError(
        f"Failed to obtain valid {response_model.__name__} after {max_retries + 1} attempts: {last_error}"
    )
