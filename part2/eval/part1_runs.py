"""Run the agent on the Part 1 Round-1 queries and store the runs in Part 1's record format, so the
frozen Part 1 pipeline (normalize -> pool -> evidence -> D8 judge -> grade -> analyze) scores the agent
in the same pool as Asta and Google Scholar (PROTOCOL.md D14).

  python eval/part1_runs.py OWN-HARD-03 OWN-HARD-04 [--modes fast diligent]"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
PART1 = HERE.parents[1] / "part1"

from paperfinder.agent import find_papers  # noqa: E402

LABEL = {3: "Perfectly Relevant", 2: "Highly Relevant", 1: "Somewhat Relevant"}
TOPK = 20


def url_of(p: dict) -> str:
    if p.get("doi"):
        return f"https://doi.org/{p['doi']}"
    if p.get("arxiv"):
        return f"https://arxiv.org/abs/{p['arxiv']}"
    return p.get("url") or ""


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("qids", nargs="+")
    ap.add_argument("--modes", nargs="+", default=["fast", "diligent"])
    a = ap.parse_args()
    queries = {q["qid"]: q for q in map(json.loads, (PART1 / "data" / "queries.jsonl").read_text().splitlines())}
    for qid in a.qids:
        for mode in a.modes:
            run_id = f"R1-{qid}-pf_{mode}"
            path = PART1 / "runs" / f"{run_id}.json"
            if path.exists():
                print("exists", path.name)
                continue
            started = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            res = await find_papers(queries[qid]["query"], mode, keep_pool=False)
            rec = {
                "run_id": run_id, "condition": f"pf_{mode}", "qid": qid, "round": "1",
                "query_text": queries[qid]["query"], "started_at": started, "latency_s": res.latency_s,
                "system_reported_s": res.latency_s, "account": "n/a (local agent)",
                "system_messages": [], "trace": res.trace, "clarification_reply": None,
                "results": [{"rank": i, "title": p["title"], "url": url_of(p), "authors": ", ".join(p["authors"]),
                             "year": p["year"], "venue": p["venue"], "system_relevance": LABEL[p["level"]],
                             "system_explanation": (p["judgement"] or {}).get("summary")}
                            for i, p in enumerate(res.papers[:TOPK], 1)],
                "n_returned": len(res.papers), "cost": res.cost, "analysis": res.analysis,
                "notes": "Automatic run of part2/paperfinder (PROTOCOL.md D14); latency_s is wall time of find_papers.",
            }
            path.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
            print(f"wrote {path.name}: {len(res.papers)} papers, {res.latency_s}s, {json.dumps(res.cost)}")


if __name__ == "__main__":
    asyncio.run(main())
