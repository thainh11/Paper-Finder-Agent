"""Paper record and the de-duplicating candidate pool. Every paper remembers which retrieval
channels found it and at which rank (provenance), which the coverage estimator relies on."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field


def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


@dataclass
class Paper:
    key: str
    title: str
    abstract: str = ""
    year: int | None = None
    venue: str = ""
    authors: list[str] = field(default_factory=list)
    cited_by: int = 0
    doi: str | None = None
    arxiv: str | None = None
    openalex: str | None = None
    refs: list[str] = field(default_factory=list)
    url: str = ""
    found_by: dict[str, int] = field(default_factory=dict)  # channel -> best (1-based) rank
    sim: float | None = None  # embedding similarity to the query
    judgement: dict | None = None  # {"criteria": {name: {relevance, snippet}}, "summary": str}
    score: float | None = None  # weighted criteria score in [0, 1]
    level: int | None = None  # 0..3 like Asta: not / somewhat / highly / perfectly relevant

    def as_prompt(self) -> str:
        meta = ", ".join(str(x) for x in (self.venue, self.year) if x)
        abstract = self.abstract or "(abstract not available)"
        return f"Title: {self.title}\n{('Published: ' + meta) if meta else ''}\nAbstract: {abstract}".strip()

    def merge(self, other: "Paper") -> None:
        for f in ("abstract", "venue", "doi", "arxiv", "openalex", "url"):
            if not getattr(self, f) and getattr(other, f):
                setattr(self, f, getattr(other, f))
        self.year = self.year or other.year
        self.authors = self.authors or other.authors
        self.refs = self.refs or other.refs
        self.cited_by = max(self.cited_by, other.cited_by)
        if len(other.abstract) > len(self.abstract):
            self.abstract = other.abstract
        for ch, r in other.found_by.items():
            self.found_by[ch] = min(r, self.found_by.get(ch, r))

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("refs")
        return d


class Pool:
    """Candidates keyed by any of DOI, arXiv id, OpenAlex id or normalised title."""

    def __init__(self) -> None:
        self.papers: dict[str, Paper] = {}
        self._alias: dict[str, str] = {}

    def _aliases(self, p: Paper) -> list[str]:
        out = [f"t:{norm_title(p.title)}"] if len(norm_title(p.title)) > 15 else []
        out += [f"d:{p.doi}"] if p.doi else []
        out += [f"a:{p.arxiv}"] if p.arxiv else []
        out += [f"w:{p.openalex}"] if p.openalex else []
        return out

    def find(self, p: Paper) -> Paper | None:
        for a in self._aliases(p):
            if a in self._alias:
                return self.papers[self._alias[a]]
        return None

    def add(self, p: Paper, channel: str, rank: int) -> tuple[Paper, bool]:
        """Insert or merge; returns (pooled paper, is_new)."""
        p.found_by = {channel: rank}
        existing = self.find(p)
        if existing:
            existing.merge(p)
            target, new = existing, False
        else:
            self.papers[p.key] = p
            target, new = p, True
        for a in self._aliases(target):
            self._alias.setdefault(a, target.key)
        return target, new

    def __len__(self) -> int:
        return len(self.papers)

    def __iter__(self):
        return iter(self.papers.values())
