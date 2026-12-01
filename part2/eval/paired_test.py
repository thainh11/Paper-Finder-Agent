"""Paired comparison of answer policies on the same queries (the p-values and balanced accuracies in
RESULTS.md R1/R1b). Each SPEC is RUN_GLOB:POLICY, where RUN_GLOB matches verified run directories and POLICY
is one of score_answer.POLICIES.

  python paired_test.py "runs/complit-setting_*-fast-s2-v2.1+verify2:answer" "runs/complit-setting_*-fast-s2-v2.1+verify:verified"

Prints, for each spec, balanced accuracy (mean of the standard and unmet accuracies, 95% bootstrap CI) and
the accuracy on queries whose target is in the baseline top 20. Then exact two-sided McNemar tests of the first
spec against every other spec, over all queries and over the target-in-top-20 queries."""
from __future__ import annotations

import argparse
import glob
import json
import random
import statistics as st
from math import comb
from pathlib import Path

from score_answer import score_one


def load(spec: str) -> tuple[str, dict[str, dict]]:
    pattern, policy = spec.rsplit(":", 1)
    rows = {}
    for d in sorted(glob.glob(pattern)):
        for f in sorted(Path(d).glob("*.json")):
            r = score_one(json.loads(f.read_text()))
            rows[f.stem] = {"correct": r[policy], "cond": bool(r.get("target_retrieved@20"))}
    return spec, rows


def mcnemar(a: list[float], b: list[float]) -> tuple[int, int, float]:
    n01 = sum(1 for x, y in zip(a, b) if x and not y)
    n10 = sum(1 for x, y in zip(a, b) if y and not x)
    n = n01 + n10
    p = min(1.0, 2 * sum(comb(n, k) for k in range(min(n01, n10) + 1)) / 2 ** n) if n else 1.0
    return n01, n10, p


def balanced(rows: dict[str, dict], keys: list[str], rng: random.Random, b: int = 2000) -> tuple[float, float, float]:
    sets = {s: [rows[k]["correct"] for k in keys if k.startswith(s)] for s in ("standard", "unmet")}
    sets = {s: xs for s, xs in sets.items() if xs}
    point = st.mean(st.mean(xs) for xs in sets.values())
    boots = sorted(st.mean(st.mean(rng.choices(xs, k=len(xs))) for xs in sets.values()) for _ in range(b))
    return point, boots[int(0.025 * b)], boots[int(0.975 * b) - 1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("specs", nargs="+")
    a = ap.parse_args()
    loaded = [load(s) for s in a.specs]
    keys = sorted(set.intersection(*(set(r) for _, r in loaded)))
    rng = random.Random(0)
    print(f"{len(keys)} queries present in every spec\n")
    print("| spec | balanced accuracy [95% CI] | standard, target in top 20 | unmet, target in top 20 |")
    print("|---|---|---|---|")
    for spec, rows in loaded:
        pt, lo, hi = balanced(rows, keys, rng)
        cell = {s: [rows[k]["correct"] for k in keys if k.startswith(s) and rows[k]["cond"]] for s in ("standard", "unmet")}
        print(f"| {spec} | {pt:.3f} [{lo:.2f}, {hi:.2f}] | "
              + " | ".join(f"{sum(cell[s]):.0f}/{len(cell[s])}" for s in ("standard", "unmet")) + " |")
    base_spec, base = loaded[0]
    print(f"\nExact McNemar, {base_spec} vs each other spec: (only first correct, only other correct, p)")
    for spec, rows in loaded[1:]:
        cond = [k for k in keys if base[k]["cond"]]
        print(f"  vs {spec}: all {mcnemar([base[k]['correct'] for k in keys], [rows[k]['correct'] for k in keys])}"
              f"; target in top 20 {mcnemar([base[k]['correct'] for k in cond], [rows[k]['correct'] for k in cond])}")


if __name__ == "__main__":
    main()
