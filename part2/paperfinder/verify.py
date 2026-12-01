"""Part 3: constraint verification and grounded abstention.

Asta (and the baseline agent) aggregates criteria additively: score = sum(w * label / 3). Every judged
criterion is a *required* one, yet a paper that clearly fails a criterion of weight 0.3 still scores 0.7
("highly relevant"), and the verdict comes from title + abstract only.

This stage takes the top-V papers of the baseline ranking and re-checks every criterion against the
open-access full text, with a verdict scheme that separates "not satisfied" from "unknown" and a
verbatim-quote check. Aggregation is non-compensatory: one failed criterion refutes the paper.
The answer is then grounded: either papers verified on every criterion, or an explicit abstention
with the criteria no candidate satisfied (gaps) and the near-misses that fail exactly one criterion.
Runs online (agent) or offline on a saved result (same pool, clean ablation).

Verifier versions (EVAL_LOG E5):
  v1  checks the analyzer's retrieval criteria; a decisive verdict needs a quote that exists in the paper.
  v2  (a) checks an exhaustive requirement checklist extracted from the request for verification only, so explicit
      values, settings and result claims are never merged away; (b) re-reads every "satisfied" verdict's quote in a
      separate call and turns it into "not_satisfied" when the quote itself states the opposite (a quote that exists
      is not necessarily a quote that supports); (c) answers with a paper that has no refuted requirement and at most
      one requirement left open (status "likely"), since a 6-8 item checklist rarely has every item stated in text."""
from __future__ import annotations

import asyncio
import json

from . import fulltext
from .llm import LLMError, chat_json
from .models import norm_title

TOP_V = {"fast": 10, "diligent": 20}
VERIFIER = "v2"  # default for the agent and service; v1 kept for paired comparison
FULLTEXT_WORDS = 12000
VERDICTS = ("satisfied", "partial", "not_satisfied", "unknown")

PROMPT = """You are an expert reviewer checking whether ONE scientific paper satisfies the criteria of a literature search request.

Search request:
<<<
{query}
>>>

Criteria:
{criteria}

For EACH criterion return:
- "verdict": satisfied | partial | not_satisfied | unknown
  - satisfied: the provided text clearly shows the property.
  - partial: the property holds only in part or only loosely.
  - not_satisfied: the provided text shows the property does NOT hold. For an exclusion ("not X"), not_satisfied means the paper HAS X.
  - unknown: the provided text is insufficient to decide. Do not guess from memory of the paper.
- "evidence": a verbatim quote (<= 40 words) copied from the paper text supporting the verdict, or "" for unknown.

Use only the paper text the user provides. Output JSON: {{"criteria": [{{"name": <criterion name exactly as given>, "verdict": ..., "evidence": ...}}, ...]}}"""

REQ_PROMPT = """Turn a literature-search request into a checklist that a reviewer will verify against each candidate paper's text.

Each item is ONE atomic, checkable requirement about the paper's content: what it proposes, uses, studies, evaluates, or reports.
- Include every explicit requirement, especially specific values, numbers, settings, named models, datasets or baselines, and claims about results or comparisons the paper must show. Keep exact values and directions (e.g. "A outperforms B when X").
- One requirement per item: never merge two requirements into one item. Do not invent requirements.
- An exclusion ("not X", "without Y") is a requirement.
- Skip the user's background, motivation and goals unless they constrain the paper itself. Ignore publication year, venue and authors.

Output JSON {"requirements": [{"name": short unique snake_case name, "description": one sentence a reviewer can check against the paper text}]} with 1 to 8 items."""

SUPPORT_PROMPT = """You check quotes taken from a scientific paper. For each item, decide what the QUOTE ALONE shows about the criterion:
- "holds": the quote states or directly implies that the criterion is true for this paper.
- "fails": the quote states or implies that the criterion is false for this paper, including a reversed comparison or trend, a different value, or swapped settings.
- "neither": the quote is related but does not settle the criterion.
Read numbers, directions of comparisons and which setting each value belongs to carefully.
Output JSON {"checks": [{"name": <item name exactly as given>, "result": "holds" | "fails" | "neither"}, ...]}"""


def _quote_found(quote: str, hay: str) -> bool:
    parts = [norm_title(x) for x in quote.split("...")]
    return all(p in hay for p in parts if p)


def _status(verdicts: dict[str, dict], version: str = "v1") -> str:
    vs = [v["verdict"] for v in verdicts.values()]
    if "not_satisfied" in vs:
        return "refuted"
    if vs and all(v == "satisfied" for v in vs):
        return "verified"
    # v2: no refutation and exactly one requirement left open (unknown / partial)
    return "likely" if version == "v2" and sum(v != "satisfied" for v in vs) == 1 else "uncertain"


async def extract_requirements(query: str) -> list[dict]:
    try:
        raw = await chat_json(REQ_PROMPT, query, max_tokens=900)
    except LLMError:
        return []
    out, seen = [], set()
    for r in raw.get("requirements") or []:
        if isinstance(r, dict) and r.get("name") and r.get("description") and str(r["name"]).lower() not in seen:
            seen.add(str(r["name"]).lower())
            out.append({"name": str(r["name"]).strip(), "description": str(r["description"]).strip()})
    return out[:8]


async def _support_check(criteria: list[dict], out: dict[str, dict]) -> None:
    """v2: a "satisfied" verdict whose own quote shows the opposite becomes "not_satisfied". Mutates `out`.
    Only contradictions change a verdict: on dev, also downgrading quotes that merely do not settle the
    criterion ("neither") turned 15 true verdicts on gold papers into unknowns (EVAL_LOG E5)."""
    items = [{"name": c["name"], "criterion": c["description"], "quote": out[c["name"]]["evidence"]}
             for c in criteria if out[c["name"]]["verdict"] in ("satisfied", "not_satisfied")]
    if not items:
        return
    try:
        raw = await chat_json(SUPPORT_PROMPT, json.dumps(items, indent=1, ensure_ascii=False), max_tokens=600)
    except LLMError:
        return
    res = {str(c.get("name", "")).strip().lower(): c.get("result") for c in raw.get("checks") or [] if isinstance(c, dict)}
    for it in items:
        v = out[it["name"]]
        v["support"] = res.get(it["name"].lower(), "neither")
        if v["verdict"] == "satisfied" and v["support"] == "fails":
            v["verdict_before_support_check"] = "satisfied"
            v["verdict"] = "not_satisfied"


async def verify_paper(query: str, criteria: list[dict], p: dict, version: str = VERIFIER) -> dict:
    text = await fulltext.fetch(p["key"], p.get("arxiv"), p.get("openalex"))
    source = "fulltext" if text else "abstract"
    body = (f"Title: {p['title']}\nVenue / year: {p.get('venue') or 'n/a'} / {p.get('year') or 'n/a'}\n"
            f"Abstract: {p.get('abstract') or '(none)'}\n"
            + (f"Full text (truncated to {FULLTEXT_WORDS} words):\n{fulltext.words(text, FULLTEXT_WORDS)}" if text
               else "Full text: not available."))
    crit_txt = json.dumps([{"name": c["name"], "description": c["description"]} for c in criteria], indent=1)
    try:
        raw = await chat_json(PROMPT.format(query=query, criteria=crit_txt), body, max_tokens=1200)
    except LLMError:
        return {"source": source, "criteria": {}, "status": "uncertain", "error": "verifier failed"}
    got = {}
    for c in raw.get("criteria") or []:
        if isinstance(c, dict) and c.get("name"):
            got[str(c["name"]).strip().lower()] = c
    hay = norm_title(f"{p['title']} {p.get('abstract') or ''} {text}")
    out = {}
    for c in criteria:
        v = got.get(c["name"].lower(), {})
        verdict = v.get("verdict") if v.get("verdict") in VERDICTS else "unknown"
        ev = str(v.get("evidence") or "")
        grounded = bool(ev) and _quote_found(ev, hay)
        if verdict in ("satisfied", "not_satisfied") and not grounded:
            verdict = "unknown"  # a decisive verdict must rest on a quote that exists in the paper
        out[c["name"]] = {"verdict": verdict, "evidence": ev if grounded else "", "quote_found": grounded}
    if version == "v2":
        await _support_check(criteria, out)
    return {"source": source, "criteria": out, "status": _status(out, version)}


def build_answer(criteria: list[dict], papers: list[dict]) -> dict:
    checked = [p for p in papers if p.get("verification")]
    if not checked:  # no candidates or retrieval failed: no basis for either an answer or an abstention
        return {"status": "unchecked", "checked": 0, "verified": 0, "coverage": {c["name"]: 0 for c in criteria},
                "gaps": [], "near_misses": [],
                "message": "No paper was checked against the criteria, so the agent can neither answer nor abstain."}
    verified = [p for p in checked if p["status"] == "verified"]
    likely = [p for p in checked if p["status"] == "likely"]
    coverage = {c["name"]: sum(p["verification"]["criteria"].get(c["name"], {}).get("verdict") == "satisfied"
                               for p in checked) for c in criteria}
    near = []
    for p in checked:
        crit = p["verification"]["criteria"]
        failed = [n for n, v in crit.items() if v["verdict"] == "not_satisfied"]
        if len(failed) == 1 and all(v["verdict"] == "satisfied" for n, v in crit.items() if n != failed[0]):
            near.append({"key": p["key"], "title": p["title"], "fails": failed[0],
                         "evidence": crit[failed[0]]["evidence"]})
    gaps = [n for n, k in coverage.items() if k == 0]
    if verified or likely:
        msg = (f"{len(verified)} of {len(checked)} checked papers satisfy every criterion in their full text or abstract"
               + (f"; {len(likely)} more {'satisfies' if len(likely) == 1 else 'satisfy'} all but one criterion"
                  " that the text leaves open" if likely else "") + ".")
    elif near:
        msg = (f"No checked paper satisfies every criterion. {len(near)} near-miss"
               f"{' satisfies' if len(near) == 1 else 'es satisfy'} all but one; "
               f"criteria never satisfied: {', '.join(gaps) or 'none'}.")
    else:
        msg = f"No checked paper satisfies every criterion; criteria never satisfied: {', '.join(gaps) or 'none'}."
    return {"status": "found" if verified or likely else "none", "checked": len(checked), "verified": len(verified),
            "likely": len(likely), "coverage": coverage, "gaps": gaps, "near_misses": near[:5], "message": msg}


async def verify_result(res: dict, top_v: int | None = None, version: str = VERIFIER) -> dict:
    """Add `verification`/`status`/`baseline_rank` to the top-V papers of a result dict, re-rank
    (verified, then unchecked/uncertain, then refuted) and attach `answer`. Mutates and returns res."""
    criteria = res["analysis"]["criteria"]
    if version == "v2":
        criteria = await extract_requirements(res["query"]) or criteria
    papers = res["papers"]
    for i, p in enumerate(papers, 1):
        p["baseline_rank"] = i
        p["status"] = None
        p.pop("verification", None)
    v = top_v or TOP_V.get(res.get("mode", "fast"), 10)
    targets = papers[:v]
    results = await asyncio.gather(*(verify_paper(res["query"], criteria, p, version) for p in targets))
    for p, r in zip(targets, results):
        p["verification"], p["status"] = r, r["status"]
    # verified and likely form one answer tier in baseline order (the policy chosen on dev, EVAL_LOG E5)
    order = {"verified": 0, "likely": 0, None: 1, "uncertain": 1, "refuted": 2}
    res["papers"] = sorted(papers, key=lambda p: (order[p["status"]], p["baseline_rank"]))
    res["answer"] = {**build_answer(criteria, res["papers"]), "verifier": version, "requirements": criteria}
    return res
