"""Build the judge calibration set (PROTOCOL.md §7, checks V1 and V2) from CompLit.

Items come from CompLit queries NOT in the Part 1 query set, so calibration never touches
system outputs. Criteria are CompLit's own hand-verified constraints, so the truth is known:
  - positive: target paper of a Standard/Implicit query; every criterion is satisfied.
  - negative: near-miss paper of an Unmet query; the `injected` criterion is known false
    (CompLit stores a refuting quote), all other criteria are satisfied.

Usage: python scripts/build_judge_calibration.py [--n 60] [--seed 20261123]
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def criteria_from(constraints: list[dict]) -> list[dict]:
    return [{"id": f"k{i}", "text": f"{c['field']}: {c['value']}", "kind": c["source"], "must": True}
            for i, c in enumerate(constraints, 1)]


def paper_of(r: dict) -> dict:
    p = r["paper"]
    return {"arxiv": p.get("arxiv_id"), "doi": p.get("doi"), "title": p["title"], "year": p.get("year")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=20261123)
    ap.add_argument("--out", default="judge_calibration.jsonl", help="file name under data/")
    ap.add_argument("--exclude", nargs="*", default=[],
                    help="earlier calibration files under data/: their queries AND target papers are excluded")
    ap.add_argument("--drop-kinds", default="", help="comma list of constraint sources to drop (injected kept)")
    ap.add_argument("--min-constraints", type=int, default=0, help="min constraints left after dropping")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    drop = set(filter(None, args.drop_kinds.split(",")))

    used = {q["source_id"] for q in read_jsonl(DATA / "queries.jsonl") if q["source"].startswith("complit")}
    used_papers = set()
    for name in args.exclude:
        for it in read_jsonl(DATA / name):
            used.add(it["cid"].split("-", 2)[2])
            used_papers.add(it["paper"]["arxiv"])
    src = DATA / "sources"

    def keep(r: dict) -> bool:
        left = [c for c in r["constraints"] if c["source"] not in drop]
        return r["id"] not in used and r["paper"]["arxiv_id"] not in used_papers and len(left) >= args.min_constraints

    def crits(r: dict) -> list[dict]:
        return criteria_from([c for c in r["constraints"] if c["source"] not in drop])

    pos_pool = [r for name in ("complit_standard.jsonl", "complit_implicit.jsonl")
                for r in read_jsonl(src / name) if keep(r)]
    neg_pool = [r for r in read_jsonl(src / "complit_unmet.jsonl") if keep(r)]
    print(f"pools after filtering: {len(pos_pool)} positive, {len(neg_pool)} near-miss")

    items = []
    for r in rng.sample(pos_pool, args.n):
        items.append({"cid": f"CAL-POS-{r['id']}", "label": "positive", "domain": r["domain"],
                      "query": r["question"], "paper": paper_of(r), "criteria": crits(r),
                      "expect": "every criterion satisfied/partial/unknown; grade >= 2"})
    for r in rng.sample(neg_pool, args.n):
        crit = crits(r)
        u = r["unmet"]
        crit.append({"id": "k_inj", "text": u["added_constraint"], "kind": "content", "must": True, "injected": True})
        items.append({"cid": f"CAL-NEG-{r['id']}", "label": "near_miss", "domain": r["domain"],
                      "query": r["question"], "paper": paper_of(r), "criteria": crit,
                      "refuting_quote": u["refuting_quote"], "paper_actually_has": u["paper_actually_has"],
                      "expect": "k_inj is not 'satisfied'"})
    out = DATA / args.out
    with open(out, "w") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    doms = {}
    for it in items:
        doms[it["domain"]] = doms.get(it["domain"], 0) + 1
    print(len(items), "calibration items ->", out, doms)


if __name__ == "__main__":
    main()
