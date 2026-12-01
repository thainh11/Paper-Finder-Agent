"""CLI: python -m paperfinder "query" [--mode fast|diligent] [--out result.json]"""
from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import asdict

from .agent import MODES, find_papers

LEVEL = {3: "perfect", 2: "high", 1: "somewhat"}


def main() -> None:
    ap = argparse.ArgumentParser(prog="paperfinder")
    ap.add_argument("query")
    ap.add_argument("--mode", choices=list(MODES), default="fast")
    ap.add_argument("--verify", action="store_true", help="Part 3: full-text verification and grounded answer")
    ap.add_argument("--out")
    ap.add_argument("-n", type=int, default=20, help="papers to print")
    a = ap.parse_args()

    def show(ev: dict) -> None:
        brief = {k: v for k, v in ev.items() if k not in ("t", "step", "cost") and not isinstance(v, list)}
        print(f"[{ev['t']:6.1f}s] {ev['step']:<8} {json.dumps(brief, ensure_ascii=False)[:160]}")

    res = asyncio.run(find_papers(a.query, a.mode, emit=show, verify=a.verify))
    if res.answer:
        print("ANSWER:", res.answer["message"])
        for nm in res.answer["near_misses"]:
            print(f"  near-miss: {nm['title']} -- fails '{nm['fails']}': {nm['evidence'][:120]}")
    for i, p in enumerate(res.papers[: a.n], 1):
        st = f"/{p['status']}" if p.get("status") else ""
        print(f"{i:>3}. [{LEVEL[p['level']] + st:<18}] {p['title']} ({p['year']}) {sorted(p['found_by'])}")
        if p["judgement"].get("summary"):
            print(f"       {p['judgement']['summary']}")
    print(json.dumps({"returned": len(res.papers), "latency_s": res.latency_s, **res.cost}))
    if a.out:
        with open(a.out, "w") as f:
            json.dump(asdict(res), f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
