"""Provider-agnostic LLM client protocol."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel

from factory.contracts.session import TokenUsage


class LLMResponse(BaseModel):
    content: str
    usage: TokenUsage
    stop_reason: str = ""


class LLMClient(Protocol):
    def complete(
        self,
        *,
        system: str,
        user: str,
        model: str,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse: ...
