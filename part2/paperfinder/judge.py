"""Per-criterion relevance judgement, adapted from Asta's
`relevance_criteria_judgement_prompt_with_relevant_snippets_after`. Scores follow Asta:
label -> 3/1/0, score = sum(weight * label / 3), level thresholds 0.25 / 0.67 / 0.99.
Added here: each quoted snippet is checked against the paper text (`verified`)."""
from __future__ import annotations

import asyncio
import json
import re

from .analyzer import Analysis
from .llm import LLMError, chat_json
from .models import Paper, norm_title

PROMPT = """Judge how relevant the following paper is to each of the provided criteria. For each criterion, consider its entire description when making your judgement. You see only the title and abstract: judge what they state or clearly imply, do not assume content that is not there.

For each criterion, output:
- "relevance": one of "Perfectly Relevant", "Somewhat Relevant", "Not Relevant".
- "snippet": EXACT text copied from the title or abstract (up to 20 words) that best shows the relevance; null if "Not Relevant".

Also output "summary": up to 30 words for a user skimming results, starting with actionable information ("Uses X to ..."), saying for partial matches why it is close but not a perfect match; null if not relevant to any criterion.

Output JSON: {{"criteria": {{<criterion name exactly as given>: {{"relevance": ..., "snippet": ...}}, ...}}, "summary": ...}}

Criteria:
{criteria}"""

LABEL = {"perfectly relevant": 3, "highly relevant": 2, "somewhat relevant": 1, "not relevant": 0}
THRESHOLDS = (0.25, 0.67, 0.99)


def level_of(score: float) -> int:
    return sum(score > t for t in THRESHOLDS)


def _verified(snippet: str | None, text: str) -> bool:
    if not snippet:
        return False
    hay = norm_title(text)
    return all(norm_title(part) in hay for part in snippet.split("...") if norm_title(part))


async def judge_one(an: Analysis, p: Paper) -> None:
    criteria = json.dumps([{"name": c.name, "description": c.description} for c in an.criteria], indent=1)
    try:
        raw = await chat_json(PROMPT.format(criteria=criteria), p.as_prompt(), max_tokens=700)
    except LLMError:
        p.judgement, p.score, p.level = {"error": "judge failed"}, 0.0, 0
        return
    got = {re.sub(r"\s+", " ", k).strip().lower(): v for k, v in (raw.get("criteria") or {}).items() if isinstance(v, dict)}
    crit, score = {}, 0.0
    text = f"{p.title} {p.abstract}"
    for c in an.criteria:
        v = got.get(c.name.lower(), {})
        lab = LABEL.get(str(v.get("relevance", "")).strip().lower(), 0)
        snip = v.get("snippet") if lab else None
        crit[c.name] = {"relevance": lab, "snippet": snip, "verified": _verified(snip, text)}
        score += c.weight * lab / 3
    p.score = round(min(score, 1.0), 4)
    p.level = level_of(p.score)
    p.judgement = {"criteria": crit, "summary": raw.get("summary") if p.level else None}


async def judge_all(an: Analysis, papers: list[Paper]) -> None:
    await asyncio.gather(*(judge_one(an, p) for p in papers if p.judgement is None))
