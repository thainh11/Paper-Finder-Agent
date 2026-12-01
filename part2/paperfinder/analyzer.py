"""Query analysis: one structured LLM call that yields intent, weighted relevance criteria
(adapted from Asta's `_identify_relevance_criteria` prompt), metadata constraints and search queries."""
from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, field

from .config import SETTINGS
from .llm import chat_json

PROMPT = """You analyse a researcher's request for scientific papers and plan a literature search.
Today is {today}.

Return a JSON object with these keys:

"intent": "specific" if the user wants one particular known paper (they give its title, a close paraphrase of it, or an unambiguous description such as "the original Transformer paper"); otherwise "set".
"title_guess": for intent "specific", the exact title of that paper if you know it, else null.
"criteria": relevance criteria that a paper must meet, used later to judge each candidate paper from its title and abstract.
  - Each item: {{"name": short unique name, "description": one precise sentence a judge can verify, "weight": number in (0,1]}}. Weights sum to 1.
  - 1 to 4 criteria. Do not lose required relations between concepts: for "LLMs for NLP", one criterion must capture *LLMs applied to NLP*, not "LLMs" and "NLP" separately.
  - If the request excludes something ("not using X", "without Y"), state the exclusion inside the description of the criterion it restricts.
  - Content only: authors, years, venues, and words like "recent" or "seminal" are metadata, not criteria.
"metadata": {{"year_min": int|null, "year_max": int|null, "venues": [..], "authors": [..]}} taken only from explicit years, venues and author names in the request. Vague time words ("recent", "classic", "early", "seminal") never set years.
"ranking": "recent" if the user asks for recent/latest work, "influential" if they ask for seminal/highly cited work, else "relevance".
"keyword_queries": 3 to 4 short keyword queries (3-6 words each, no boolean operators) for a lexical search engine, covering different phrasings and the specific technical terms a matching paper would use.
"semantic_queries": 2 to 3 one-sentence descriptions of what a matching paper's abstract would say, for a dense retriever.
"""


@dataclass
class Criterion:
    name: str
    description: str
    weight: float


@dataclass
class Analysis:
    query: str
    intent: str
    title_guess: str | None
    criteria: list[Criterion]
    year_min: int | None = None
    year_max: int | None = None
    venues: list[str] = field(default_factory=list)
    authors: list[str] = field(default_factory=list)
    ranking: str = "relevance"
    keyword_queries: list[str] = field(default_factory=list)
    semantic_queries: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def years(self) -> dict:
        return {"year_min": self.year_min, "year_max": self.year_max}


def _int(x) -> int | None:
    try:
        return int(x) if x not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _normalise(query: str, raw: dict) -> Analysis:
    crit = []
    for c in raw.get("criteria") or []:
        if isinstance(c, dict) and c.get("name") and c.get("description"):
            name = str(c["name"]).strip()
            if name not in {x.name for x in crit}:
                crit.append(Criterion(name, str(c["description"]).strip(), max(float(c.get("weight") or 0), 0.05)))
    if not crit:  # the judge needs at least one criterion
        crit = [Criterion("matches request", f"The paper matches this request: {query}", 1.0)]
    total = sum(c.weight for c in crit)
    for c in crit:
        c.weight = round(c.weight / total, 4)
    meta = raw.get("metadata") or {}
    intent = "specific" if raw.get("intent") == "specific" else "set"
    kq = [str(q) for q in raw.get("keyword_queries") or [] if str(q).strip()][:4] or [query[:200]]
    sq = [str(q) for q in raw.get("semantic_queries") or [] if str(q).strip()][:3] or [query]
    return Analysis(
        query=query, intent=intent, title_guess=(raw.get("title_guess") or None) if intent == "specific" else None,
        criteria=crit, year_min=_int(meta.get("year_min")), year_max=_int(meta.get("year_max")),
        venues=[str(v) for v in meta.get("venues") or []], authors=[str(a) for a in meta.get("authors") or []],
        ranking=raw.get("ranking") if raw.get("ranking") in ("recent", "influential") else "relevance",
        keyword_queries=kq, semantic_queries=sq)


async def analyze(query: str) -> Analysis:
    today = SETTINGS.today or dt.date.today().isoformat()
    raw = await chat_json(PROMPT.format(today=today), query, max_tokens=1200)
    return _normalise(query, raw)
