"""
Token and Usage Metrics Tracker for Agent Factory.
Tracks prompt tokens, completion tokens, latency, and estimated cost per stage.
"""
import time
from typing import List, Dict, Any


class UsageRecord:
    def __init__(
        self,
        stage: str,
        prompt_tokens: int,
        completion_tokens: int,
        duration_seconds: float,
        cost_usd: float,
    ):
        self.stage = stage
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.total_tokens = prompt_tokens + completion_tokens
        self.duration_seconds = duration_seconds
        self.cost_usd = cost_usd
        self.timestamp = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stage": self.stage,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "duration_seconds": round(self.duration_seconds, 2),
            "cost_usd": round(self.cost_usd, 6),
        }


class UsageTracker:
    def __init__(self, price_input_per_1m: float = 0.20, price_output_per_1m: float = 0.60):
        self.price_input_per_1m = price_input_per_1m
        self.price_output_per_1m = price_output_per_1m
        self.records: List[UsageRecord] = []

    def record_call(
        self,
        stage: str,
        prompt_tokens: int,
        completion_tokens: int,
        duration_seconds: float,
    ) -> UsageRecord:
        cost = (
            (prompt_tokens / 1_000_000.0) * self.price_input_per_1m
            + (completion_tokens / 1_000_000.0) * self.price_output_per_1m
        )
        rec = UsageRecord(
            stage=stage,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            duration_seconds=duration_seconds,
            cost_usd=cost,
        )
        self.records.append(rec)
        return rec

    @property
    def total_prompt_tokens(self) -> int:
        return sum(r.prompt_tokens for r in self.records)

    @property
    def total_completion_tokens(self) -> int:
        return sum(r.completion_tokens for r in self.records)

    @property
    def total_tokens(self) -> int:
        return sum(r.total_tokens for r in self.records)

    @property
    def total_duration(self) -> float:
        return sum(r.duration_seconds for r in self.records)

    @property
    def total_cost_usd(self) -> float:
        return sum(r.cost_usd for r in self.records)

    def stage_breakdown(self) -> Dict[str, Dict[str, Any]]:
        breakdown: Dict[str, Dict[str, Any]] = {}
        for r in self.records:
            if r.stage not in breakdown:
                breakdown[r.stage] = {
                    "calls": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "duration": 0.0,
                    "cost_usd": 0.0,
                }
            entry = breakdown[r.stage]
            entry["calls"] += 1
            entry["prompt_tokens"] += r.prompt_tokens
            entry["completion_tokens"] += r.completion_tokens
            entry["total_tokens"] += r.total_tokens
            entry["duration"] += r.duration_seconds
            entry["cost_usd"] += r.cost_usd
        return breakdown

    def format_table(self) -> str:
        """Render a clean terminal table of usage and costs."""
        breakdown = self.stage_breakdown()
        lines = []
        header = f"{'STAGE':<16} | {'CALLS':<5} | {'PROMPT':<8} | {'COMPL':<8} | {'TOTAL':<8} | {'TIME (s)':<8} | {'EST. COST':<10}"
        sep = "-" * len(header)
        lines.append(sep)
        lines.append(header)
        lines.append(sep)
        for stage, data in breakdown.items():
            lines.append(
                f"{stage:<16} | {data['calls']:<5} | {data['prompt_tokens']:<8} | {data['completion_tokens']:<8} | "
                f"{data['total_tokens']:<8} | {data['duration']:<8.2f} | ${data['cost_usd']:<9.5f}"
            )
        lines.append(sep)
        lines.append(
            f"{'TOTAL':<16} | {len(self.records):<5} | {self.total_prompt_tokens:<8} | {self.total_completion_tokens:<8} | "
            f"{self.total_tokens:<8} | {self.total_duration:<8.2f} | ${self.total_cost_usd:<9.5f}"
        )
        lines.append(sep)
        return "\n".join(lines)
