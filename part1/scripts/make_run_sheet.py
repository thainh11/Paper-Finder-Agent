"""Generate the manual run sheet for Part 1 (data/run_sheet.csv).

Design:
- Round 1: every query on every condition. Queries in random order, split into 3 sessions;
  within a query the conditions run back-to-back in a per-query random order (limits drift
  between systems), except that asta_diligent always follows asta_fast in the same thread.
- Round 2 (>= 24 h after round 1): 20 queries (10 dev + 10 held-out, stratified by category)
  re-run on asta_fast, gs_raw and scholar_labs to measure run-to-run stability.
- Probes: data/probes.jsonl, after round 1.

Usage: python scripts/make_run_sheet.py [--seed 20261123]
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

DILIGENT_FOLLOWUP = "Please work harder and find an extensive set of papers for this request."
CONDITIONS = ["asta_fast", "gs_raw", "gs_kw", "scholar_labs"]
DILIGENT_CATEGORIES = {"SEM", "META", "HARD", "UNMET"}
REPEAT_SYSTEMS = ["asta_fast", "gs_raw", "scholar_labs"]
GS_MAX_CHARS = 256  # Google Scholar silently truncates longer queries


def entered_text(q: dict, cond: str) -> tuple[str, str, str]:
    """(text to type, year_from, year_to) for a condition."""
    if cond == "gs_kw":
        gs = q["gs"]
        return gs["query"], gs["year_from"] or "", gs["year_to"] or ""
    return q["query"], "", ""


def row(run_id, rnd, session, order, q, cond, text, yf="", yt="", followup="", probe=""):
    return {
        "run_id": run_id, "round": rnd, "session": session, "order": order,
        "qid": q.get("qid", ""), "probe_id": probe, "split": q.get("split", ""),
        "category": q.get("category", ""), "system": cond.split("_")[0] if cond != "scholar_labs" else "scholar_labs",
        "condition": cond, "query_text": text, "followup_text": followup,
        "gs_year_from": yf, "gs_year_to": yt,
        "gs_truncated": cond.startswith("gs") and len(text) > GS_MAX_CHARS,
        "status": "todo", "operator": "", "started_at": "", "latency_s": "", "notes": "",
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261123)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    queries = [json.loads(l) for l in (DATA / "queries.jsonl").read_text().splitlines()]
    missing = [q["qid"] for q in queries if "gs" not in q]
    if missing:
        raise SystemExit(f"run build_queryset.py after rubrics.json exists; missing gs for {missing}")

    rows, order = [], 0
    shuffled = queries[:]
    rng.shuffle(shuffled)
    for i, q in enumerate(shuffled):
        session = 1 + i * 3 // len(shuffled)
        conds = CONDITIONS[:]
        rng.shuffle(conds)
        for cond in conds:
            text, yf, yt = entered_text(q, cond)
            order += 1
            rows.append(row(f"R1-{q['qid']}-{cond}", 1, session, order, q, cond, text, yf, yt))
            if cond == "asta_fast" and q["category"] in DILIGENT_CATEGORIES:
                order += 1
                rows.append(row(f"R1-{q['qid']}-asta_diligent", 1, session, order, q, "asta_diligent",
                                q["query"], followup=DILIGENT_FOLLOWUP))

    # Round 2: stratified 20-query stability subset.
    by_stratum = defaultdict(list)
    for q in queries:
        by_stratum[(q["split"], q["category"])].append(q)
    picked = []
    for split in ("dev", "heldout"):
        cats = sorted(c for s, c in by_stratum if s == split)
        k = 0
        while sum(1 for p in picked if p["split"] == split) < 10:
            pool = [q for q in by_stratum[(split, cats[k % len(cats)])] if q not in picked]
            if pool:
                picked.append(rng.choice(pool))
            k += 1
    rng.shuffle(picked)
    for q in picked:
        for cond in rng.sample(REPEAT_SYSTEMS, len(REPEAT_SYSTEMS)):
            order += 1
            rows.append(row(f"R2-{q['qid']}-{cond}", 2, 4, order, q, cond, q["query"]))

    # Probes.
    for p in (json.loads(l) for l in (DATA / "probes.jsonl").read_text().splitlines()):
        for cond in p["systems"]:
            order += 1
            rows.append(row(f"P-{p['pid']}-{cond}", "probe", 5, order, {"qid": p["base"] or ""}, cond,
                            p["query"], probe=p["pid"]))

    with open(DATA / "run_sheet.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    from collections import Counter
    print(len(rows), "runs ->", DATA / "run_sheet.csv")
    print(Counter((r["round"], r["condition"]) for r in rows))
    print("gs runs that will be truncated:", sum(r["gs_truncated"] for r in rows))


if __name__ == "__main__":
    main()
