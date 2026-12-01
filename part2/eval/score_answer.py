"""Answer-level scoring with CompLit's protocol: each policy returns ONE paper or abstains; correct = the
gold paper (answerable) or an abstention (unmet). Needs runs processed by verify_runs.py.

  python eval/score_answer.py eval/runs/complit-setting_standard-fast+verify eval/runs/complit-setting_unmet-fast+verify

Policies on the same retrieved pool and the same baseline judgements:
  always     top-1 of the baseline ranking (abstains only on an empty list)
  asta_rule  top-1 only if it is judged "perfectly relevant", else abstain (Asta shows
             "No paper perfectly matches" in that case)
  verified     Part 3 (E2 primary): top paper verified on every criterion, else abstain
  not_refuted  Part 3 (E2 secondary): top checked paper that no criterion refutes, else abstain
  answer       the agent's own answer: first paper of its answer tier, i.e. verified (verifier v1) or
               verified / one criterion open (verifier v2, E5 primary); identical to `verified` for v1 runs
"Accuracy | target in top 20" restricts to queries whose target (gold, or CompLit's near-miss for unmet) is in
the baseline top 20: the regime where answering vs abstaining is actually decided (EVAL_LOG E2)."""
from __future__ import annotations

import argparse
import json
import statistics as st
from pathlib import Path

from score import boot_ci, matches

POLICIES = ("always", "asta_rule", "verified", "not_refuted", "answer")


def answers(r: dict) -> dict[str, dict | None]:
    base = sorted(r["papers"], key=lambda p: p.get("baseline_rank", 0))
    top = base[0] if base else None
    ver = next((p for p in base if p.get("status") == "verified"), None)
    nr = next((p for p in base if p.get("status") in ("verified", "likely", "uncertain")), None)
    ans = next((p for p in base if p.get("status") in ("verified", "likely")), None)
    return {"always": top, "asta_rule": top if top and top["level"] == 3 else None,
            "verified": ver, "not_refuted": nr, "answer": ans}


def score_one(r: dict) -> dict:
    gold = r["gold"]
    near = r["meta"].get("nearest_paper")
    row = {}
    for pol, ans in answers(r).items():
        row[pol] = float(ans is None) if not gold else float(ans is not None and matches(ans, gold[0]))
        row[f"{pol}_abstain"] = float(ans is None)
        if near and ans is not None:
            row[f"{pol}_took_near_miss"] = float(matches(ans, near))
    target = gold[0] if gold else near
    if target:
        idx = next((i for i, p in enumerate(sorted(r["papers"], key=lambda p: p.get("baseline_rank", 0)), 1)
                    if matches(p, target)), None)
        row["target_retrieved@20"] = float(bool(idx and idx <= 20))
        hit = next((p for p in r["papers"] if matches(p, target)), None)
        row["target_status"] = hit.get("status") if hit else "not_returned"
        if near:  # did the abstention name the near-miss and the criterion it fails?
            row["near_miss_explained"] = float(any(matches({"title": n["title"]}, near)
                                                   for n in r["answer"]["near_misses"]))
    row["verify_latency_s"] = r.get("verify_latency_s", 0)
    row["latency_s"] = r["latency_s"]
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+", type=Path)
    a = ap.parse_args()
    for d in a.dirs:
        rows = [score_one(json.loads(p.read_text())) for p in sorted(d.glob("*.json"))]
        if not rows:
            continue
        print(f"\n### {d.name} (n = {len(rows)})\n")
        print("| policy | accuracy [95% CI] | accuracy, target in top 20 | abstain rate | answered the near-miss |")
        print("|---|---|---|---|---|")
        cond = [r for r in rows if r.get("target_retrieved@20")]
        for pol in POLICIES:
            xs = [r[pol] for r in rows]
            lo, hi = boot_ci(xs)
            nm = [r[f"{pol}_took_near_miss"] for r in rows if f"{pol}_took_near_miss" in r]
            print(f"| {pol} | {st.mean(xs):.3f} [{lo:.2f}, {hi:.2f}] | {sum(r[pol] for r in cond):.0f}/{len(cond)} "
                  f"| {st.mean(r[pol + '_abstain'] for r in rows):.3f} | {f'{sum(nm):.0f}/{len(rows)}' if nm else '-'} |")
        tr = [r["target_retrieved@20"] for r in rows if "target_retrieved@20" in r]
        sts: dict[str, int] = {}
        for r in rows:
            if "target_status" in r:
                sts[str(r["target_status"])] = sts.get(str(r["target_status"]), 0) + 1
        print(f"\ntarget (gold or CompLit near-miss) in baseline top-20: {st.mean(tr):.3f}; "
              f"target verification status: {sts}")
        if any("near_miss_explained" in r for r in rows):
            print(f"abstentions that name the near-miss: "
                  f"{sum(r.get('near_miss_explained', 0) for r in rows):.0f}/{len(rows)}")
        print(f"median latency: search {st.median(r['latency_s'] for r in rows):.0f}s + verify "
              f"{st.median(r['verify_latency_s'] for r in rows):.0f}s")


if __name__ == "__main__":
    main()
