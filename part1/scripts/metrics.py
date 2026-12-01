"""Metric definitions for the Part 1 protocol (PROTOCOL.md §5). Pure functions, no I/O.

Papers are identified by canonical ids (OpenAlex W-id after normalization). A run is a ranked
list of canonical ids (top 20 as displayed; unresolved titles keep a synthetic id and count as
non-relevant unless judged).
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence

K_LIST, K_NDCG = 20, 10
VERDICTS = ("satisfied", "partial", "not_satisfied", "unknown")


# ----------------------------------------------------------------- graded relevance from rubric
def grade(criteria: Sequence[dict], verdicts: dict[str, str]) -> int:
    """Aggregate per-criterion verdicts into a 0-3 grade (only `must` criteria decide).

    3 perfect  : every must criterion satisfied
    2 high     : none violated, exactly one partial/unknown
    1 somewhat : none violated but >=2 partial/unknown, or some violated while at least half satisfied
    0 not      : otherwise
    For negation criteria the judge already maps "has the excluded property" to not_satisfied.
    """
    must = [c["id"] for c in criteria if c["must"]] or [c["id"] for c in criteria]
    v = [verdicts.get(cid, "unknown") for cid in must]
    sat, bad = v.count("satisfied"), v.count("not_satisfied")
    soft = len(v) - sat - bad
    if bad == 0:
        return 3 if soft == 0 else 2 if soft == 1 else 1
    return 1 if sat >= len(v) / 2 else 0


def is_relevant(g: int) -> bool:
    return g >= 2


# ----------------------------------------------------------------- per-query metrics
def reciprocal_rank(ranked: Sequence[str], target: str, k: int = K_LIST) -> float:
    for i, pid in enumerate(ranked[:k], 1):
        if pid == target:
            return 1.0 / i
    return 0.0


def nav_score(ranked: Sequence[str], gold: Sequence[str], k: int = K_LIST) -> float:
    """Known-item queries: sum of reciprocal ranks of the targets / best achievable sum (1 + 1/2 + ... + 1/n).

    One target -> plain reciprocal rank. Several targets (e.g. "the BERT paper and the RoBERTa paper") ->
    1.0 only when the targets occupy the top n ranks, so a perfect system is not penalized for needing n slots.
    """
    ideal = sum(1 / i for i in range(1, len(gold) + 1))
    return sum(reciprocal_rank(ranked, g, k) for g in gold) / ideal


def success_at(ranked: Sequence[str], gold: Sequence[str], k: int) -> float:
    """Fraction of gold targets present in the top k."""
    top = set(ranked[:k])
    return sum(g in top for g in gold) / len(gold)


def set_prf(ranked: Sequence[str], gold: set[str], k: int = K_LIST) -> tuple[float, float, float]:
    """Precision, recall, F1 of the top-k set against an exact gold set (metadata queries)."""
    top = set(ranked[:k])
    hit = len(top & gold)
    p = hit / len(top) if top else 0.0
    r = hit / len(gold) if gold else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def ndcg(ranked: Sequence[str], grades: dict[str, int], k: int = K_NDCG) -> float:
    """Linear-gain nDCG@k; the ideal ranking is built from every paper judged for the query (pooled)."""
    dcg = sum(grades.get(pid, 0) / math.log2(i + 1) for i, pid in enumerate(ranked[:k], 1))
    ideal = sorted(grades.values(), reverse=True)[:k]
    idcg = sum(g / math.log2(i + 1) for i, g in enumerate(ideal, 1))
    return dcg / idcg if idcg else 0.0


def capped_recall(ranked: Sequence[str], relevant: set[str], k: int = K_LIST) -> float:
    """|top-k ∩ R| / min(|R|, k), R = pooled relevant set over all systems and runs.

    Capping keeps the score reachable (=1) when more than k relevant papers exist; it is a
    relative recall: papers no system found are invisible to it (reported as a limitation).
    """
    if not relevant:
        return float("nan")
    return len(set(ranked[:k]) & relevant) / min(len(relevant), k)


def hmean(a: float, b: float) -> float:
    return 2 * a * b / (a + b) if a + b else 0.0


def semantic_score(ranked: Sequence[str], grades: dict[str, int]) -> float:
    """Primary score for set-finding queries: hmean(capped pooled recall@20, nDCG@10).

    Mirrors AstaBench's hmean(estimated recall, nDCG) but the recall denominator is pooled
    across all compared systems instead of PaperFinder variants only.
    """
    relevant = {p for p, g in grades.items() if is_relevant(g)}
    if not relevant:
        return float("nan")  # query excluded from the semantic aggregate; reported separately
    return hmean(capped_recall(ranked, relevant), ndcg(ranked, grades))


def unique_relevant(runs: dict[str, Sequence[str]], relevant: set[str], k: int = K_LIST) -> dict[str, int]:
    """Relevant papers in each system's top k that no other system returned in its top k."""
    tops = {s: set(r[:k]) & relevant for s, r in runs.items()}
    return {s: len(t - set().union(*(o for s2, o in tops.items() if s2 != s))) for s, t in tops.items()}


# ----------------------------------------------------------------- stability
def jaccard(a: Sequence[str], b: Sequence[str], k: int = K_LIST) -> float:
    sa, sb = set(a[:k]), set(b[:k])
    return len(sa & sb) / len(sa | sb) if sa | sb else 1.0


def rbo(a: Sequence[str], b: Sequence[str], p: float = 0.9, k: int = K_LIST) -> float:
    """Extrapolated rank-biased overlap (Webber et al., 2010) on the top k of two rankings."""
    a, b = list(a[:k]), list(b[:k])
    depth = min(len(a), len(b))
    if depth == 0:
        return 1.0 if not a and not b else 0.0
    seen_a, seen_b, overlap, acc = set(), set(), 0, 0.0
    for d in range(1, depth + 1):
        x, y = a[d - 1], b[d - 1]
        if x == y:
            overlap += 1
        else:
            overlap += (x in seen_b) + (y in seen_a)
        seen_a.add(x)
        seen_b.add(y)
        acc += overlap / d * p ** d
    return overlap / depth * p ** depth + (1 - p) / p * acc


# ----------------------------------------------------------------- inference over queries
def bootstrap_ci(values: Sequence[float], n: int = 10_000, alpha: float = 0.05, seed: int = 0) -> tuple[float, float, float]:
    vals = [v for v in values if not math.isnan(v)]
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(vals, k=len(vals))) / len(vals) for _ in range(n))
    return sum(vals) / len(vals), means[int(n * alpha / 2)], means[int(n * (1 - alpha / 2)) - 1]


def paired_permutation_p(x: Sequence[float], y: Sequence[float], n: int = 10_000, seed: int = 0) -> float:
    """Two-sided sign-flip test on the mean per-query difference (queries with NaN dropped)."""
    d = [a - b for a, b in zip(x, y) if not (math.isnan(a) or math.isnan(b))]
    obs = abs(sum(d))
    rng = random.Random(seed)
    hits = sum(abs(sum(v if rng.random() < 0.5 else -v for v in d)) >= obs - 1e-12 for _ in range(n))
    return (hits + 1) / (n + 1)


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm-Bonferroni adjusted p-values."""
    order = sorted(pvals, key=pvals.get)
    out, running = {}, 0.0
    for i, key in enumerate(order):
        running = max(running, min(1.0, (len(order) - i) * pvals[key]))
        out[key] = running
    return out


def macro_overall(per_query: dict[str, float], scoring_class: Callable[[str], str]) -> float:
    """Mean over scoring classes of the mean per-query score (each class weighs the same)."""
    by = {}
    for qid, v in per_query.items():
        if not math.isnan(v):
            by.setdefault(scoring_class(qid), []).append(v)
    return sum(sum(v) / len(v) for v in by.values()) / len(by)
