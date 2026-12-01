"""Pool, judge items, grades (PROTOCOL.md §5-§6). Judged classes only: set_finding and abstain.

  python scripts/pool_and_judge.py pool                 -> judging/pool/pool.json (+ titles of unresolved papers)
  python scripts/fetch_evidence.py --pool judging/pool/pool.json
  python scripts/pool_and_judge.py build                -> judging/pool/items.jsonl (one item per (query, paper))
  # judge (frozen prompt/config, PROTOCOL.md D8): in the agent kernel or with any backend of the same signature
  #   import judge_lib as J; J.run(items, "full", completion, model="default", out_path="judging/pool/judge_main.jsonl")
  python scripts/pool_and_judge.py grade judging/pool/judge_main.jsonl [more.jsonl ...]  -> data/grades.json

Every (query, paper) pair is judged once and shared by all systems. The pool is the union of all conditions,
all rounds and probe runs of the query, plus the query's gold/seed papers (and the near-miss for abstain).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from common import DATA, ROOT, JUDGED_CLASSES, load_queries, read_jsonl, scoring_class, sha, write_json
from metrics import grade

POOL_DIR = ROOT / "judging" / "pool"
TOPK = 20


def build_pool() -> tuple[dict, dict]:
    queries = load_queries()
    results = json.loads((DATA / "norm" / "results.json").read_text())
    gold = json.loads((DATA / "norm" / "gold.json").read_text())
    from common import load_runs
    pool = {qid: set() for qid, q in queries.items() if scoring_class(q) in JUDGED_CLASSES}
    titles = {}
    for run in load_runs():
        qid = run.get("qid")
        if qid not in pool:
            continue
        for row in results.get(run["run_id"], [])[:TOPK]:
            if row["w"]:
                pool[qid].add(row["w"])
                if row["w"].startswith("U:"):
                    titles[row["w"]] = row["title"]
    for qid in pool:
        g = gold.get(qid, {})
        pool[qid].update(g.get("w", []))
        if g.get("near_miss"):
            pool[qid].add(g["near_miss"])
    return {qid: sorted(ws) for qid, ws in pool.items()}, titles


def build_items() -> list[dict]:
    from fetch_evidence import fetch_many
    queries = load_queries()
    pool = json.loads((POOL_DIR / "pool.json").read_text())
    titles = json.loads((POOL_DIR / "pool_titles.json").read_text())
    ev = fetch_many(sorted({w for ws in pool.values() for w in ws}))
    items = []
    for qid, ws in pool.items():
        q = queries[qid]
        crit = [{"id": c["id"], "text": c["text"], "must": c.get("must", True)} for c in q["rubric"]]
        for w in ws:
            e = ev.get(w) if not w.startswith("U:") else None
            e = e or {"title": titles.get(w, "(unknown title)"), "authors": "n/a", "venue": "n/a", "year": None,
                      "abstract": "", "passages": [], "level": "none"}
            items.append({"item_id": sha(qid, w), "qid": qid, "w": w, "query": q["query"], "criteria": crit,
                          "paper": {"title": e["title"], "authors": e["authors"], "venue": e["venue"], "year": e["year"]},
                          "abstract": e["abstract"], "passages": e["passages"], "level": e["level"]})
    return items


def grade_all(files: list[str]) -> dict:
    items = {it["item_id"]: it for it in read_jsonl(POOL_DIR / "items.jsonl")}
    verdicts = {}
    for f in files:  # later files override earlier ones
        for r in read_jsonl(Path(f)):
            verdicts[r["item_id"]] = r["verdicts"]
    grades, missing = {}, 0
    for iid, it in items.items():
        if iid not in verdicts:
            missing += 1
            continue
        v = {cid: d["verdict"] for cid, d in verdicts[iid].items()}
        grades.setdefault(it["qid"], {})[it["w"]] = {
            "grade": grade(it["criteria"], v), "level": it["level"],
            "verdicts": {cid: v[cid] for cid in v}}
    if missing:
        print(f"WARNING: {missing} items have no verdict yet")
    return grades


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["pool", "build", "grade"])
    ap.add_argument("files", nargs="*")
    args = ap.parse_args()
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    if args.cmd == "pool":
        pool, titles = build_pool()
        write_json(POOL_DIR / "pool.json", pool)
        write_json(POOL_DIR / "pool_titles.json", titles)
        print({"queries": len(pool), "pairs": sum(map(len, pool.values())), "unresolved": len(titles)})
    elif args.cmd == "build":
        items = build_items()
        with open(POOL_DIR / "items.jsonl", "w") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        from collections import Counter
        print(len(items), "items;", dict(Counter(it["level"] for it in items)))
    else:
        if not args.files:
            sys.exit("give at least one judge output file")
        grades = grade_all(args.files)
        write_json(DATA / "grades.json", grades)
        print("graded", sum(map(len, grades.values())), "pairs in", len(grades), "queries")


if __name__ == "__main__":
    main()
