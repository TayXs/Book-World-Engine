"""What a run did and what it cost - the log a judge (or an accountant) reads.

Every Claude call records its tokens and web searches here, labelled with the
pipeline step that made it. Pipeline stages add timestamped events. The
result travels with the digest, so the cost of a single answer is never a
guess.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(UTC)

# USD per million tokens (input, output). First-party API list prices.
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
CACHE_READ_FACTOR = 0.1
CACHE_WRITE_FACTOR = 1.25
WEB_SEARCH_USD = 10.00 / 1000  # per search


def price_for(model: str) -> tuple[float, float]:
    if model in PRICES:
        return PRICES[model]
    # Longest known prefix wins, so "claude-opus-5-5-fast" still prices sensibly.
    for known in sorted(PRICES, key=len, reverse=True):
        if model.startswith(known):
            return PRICES[known]
    return PRICES["claude-opus-5"]  # unknown: assume the expensive tier


class CallRecord(BaseModel):
    step: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    searches: int = 0
    cost_usd: float = 0.0
    at: datetime = Field(default_factory=utcnow)


class LogEvent(BaseModel):
    at: datetime = Field(default_factory=utcnow)
    stage: str
    detail: str


class RunLog(BaseModel):
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None
    events: list[LogEvent] = Field(default_factory=list)
    calls: list[CallRecord] = Field(default_factory=list)

    # ---- writing -------------------------------------------------------- #

    def event(self, stage: str, detail: str) -> None:
        self.events.append(LogEvent(stage=stage, detail=detail))

    def record(self, step: str, model: str, usage: Any, searches: int = 0) -> CallRecord:
        rec = CallRecord(
            step=step,
            model=model,
            input_tokens=_int(usage, "input_tokens"),
            output_tokens=_int(usage, "output_tokens"),
            cache_read_tokens=_int(usage, "cache_read_input_tokens"),
            cache_write_tokens=_int(usage, "cache_creation_input_tokens"),
            searches=searches,
        )
        rec.cost_usd = round(cost_of(rec), 6)
        self.calls.append(rec)
        return rec

    def finish(self) -> None:
        self.finished_at = utcnow()

    # ---- reading -------------------------------------------------------- #

    @property
    def total_cost_usd(self) -> float:
        return round(sum(c.cost_usd for c in self.calls), 4)

    @property
    def total_tokens(self) -> int:
        return sum(
            c.input_tokens + c.output_tokens + c.cache_read_tokens + c.cache_write_tokens
            for c in self.calls
        )

    @property
    def total_searches(self) -> int:
        return sum(c.searches for c in self.calls)

    @property
    def seconds(self) -> float | None:
        if self.finished_at is None:
            return None
        return round((self.finished_at - self.started_at).total_seconds(), 1)

    def by_step(self) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        for c in self.calls:
            row = out.setdefault(
                c.step, {"calls": 0, "tokens": 0, "searches": 0, "cost_usd": 0.0}
            )
            row["calls"] += 1
            row["tokens"] += c.input_tokens + c.output_tokens + c.cache_read_tokens
            row["searches"] += c.searches
            row["cost_usd"] = round(row["cost_usd"] + c.cost_usd, 6)
        return out

    def summary(self) -> dict[str, Any]:
        return {
            "seconds": self.seconds,
            "calls": len(self.calls),
            "tokens": self.total_tokens,
            "searches": self.total_searches,
            "cost_usd": self.total_cost_usd,
            "by_step": self.by_step(),
        }


def cost_of(rec: CallRecord) -> float:
    price_in, price_out = price_for(rec.model)
    return (
        rec.input_tokens * price_in
        + rec.cache_read_tokens * price_in * CACHE_READ_FACTOR
        + rec.cache_write_tokens * price_in * CACHE_WRITE_FACTOR
        + rec.output_tokens * price_out
    ) / 1_000_000 + rec.searches * WEB_SEARCH_USD


def _int(obj: Any, name: str) -> int:
    value = obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0
