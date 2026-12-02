"""Anthropic direct API client using ANTHROPIC_API_KEY."""

from __future__ import annotations

import os
from typing import Optional

import anthropic

from factory.contracts.session import TokenUsage
from factory.llm.base import LLMResponse
from factory.llm.pricing import calculate_cost_usd


class AnthropicClient:
    def __init__(self, api_key: Optional[str] = None) -> None:
        key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Export it locally or inject it from Secret Manager."
            )
        self._client = anthropic.Anthropic(api_key=key)

    def complete(
        self,
        *,
        system: str,
        user: str,
        model: str,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse:
        msg = self._client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        text_parts = [
            block.text for block in msg.content if getattr(block, "type", "") == "text"
        ]
        in_tok = msg.usage.input_tokens
        out_tok = msg.usage.output_tokens
        usage = TokenUsage(
            model=model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=calculate_cost_usd(model, in_tok, out_tok),
        )
        return LLMResponse(
            content="\n".join(text_parts),
            usage=usage,
            stop_reason=msg.stop_reason or "",
        )
