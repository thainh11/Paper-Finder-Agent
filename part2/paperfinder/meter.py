"""Per-run cost accounting. The agent sets a fresh Meter in a ContextVar at the start of each run;
asyncio tasks inherit it, so concurrent service requests are counted separately."""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import asdict, dataclass


@dataclass
class Meter:
    llm_calls: int = 0
    llm_cached: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    emb_texts: int = 0
    openalex_calls: int = 0
    openalex_cached: int = 0
    openalex_credits: int = 0
    arxiv_calls: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


METER: ContextVar[Meter] = ContextVar("meter", default=Meter())


def meter() -> Meter:
    return METER.get()
