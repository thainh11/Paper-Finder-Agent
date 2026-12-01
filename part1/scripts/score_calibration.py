"""Unblind and score the judge calibration run (PROTOCOL.md §7, deviations D1-D5).

Written before any judge output existed. Inputs: judging/calibration/blind_items.jsonl,
the answer key, and judge output JSONL files. Writes report.json and errors.md next to them.

Usage: python scripts/score_calibration.py --key judging/calibration/key.json \
           judgeA_full=judging/calibration/judgeA_full.jsonl judgeA_abstract=... judgeB_full=...
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from metrics import grade

ROOT = Path(__file__).resolve().parents[1]
CAL = ROOT / "judging" / "calibration"
THRESH = {"V1_positive_grade>=2": 0.85, "V2a_injected_not_satisfied_verdict": 0.85, "V2c_random_negative_grade0": 0.95}


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()]


def wilson(k: int, n: int, z: float = 1.96) -> dict:
    if n == 0:
        return {"rate": None, "k": 0, "n": 0}
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"rate": round(p, 3), "ci95": [round(c - h, 3), round(c + h, 3)], "k": k, "n": n}


def kappa(a: list, b: list, weights: str | None = None) -> float:
    cats = sorted(set(a) | set(b))
    idx = {c: i for i, c in enumerate(cats)}
    n, m = len(a), len(cats)
    if n == 0 or m < 2:
        return float("nan")
    obs = [[0.0] * m for _ in range(m)]
    for x, y in zip(a, b):
        obs[idx[x]][idx[y]] += 1 / n
    pa = [sum(r) for r in obs]
    pb = [sum(obs[i][j] for i in range(m)) for j in range(m)]

    def w(i, j):
        if weights == "quadratic":
            return ((cats[i] - cats[j]) / (max(cats) - min(cats))) ** 2
        return 0.0 if i == j else 1.0
    do = sum(w(i, j) * obs[i][j] for i in range(m) for j in range(m))
    de = sum(w(i, j) * pa[i] * pb[j] for i in range(m) for j in range(m))
    return round(1 - do / de, 3) if de else float("nan")


def score_one(items: dict, key: dict, out: dict) -> tuple[dict, dict]:
    """Metrics for one judge run; also returns per-item grades for agreement."""
    res, grades = {}, {}
    pos_ok = nm_inj_rej = nm_inj_ns = nm_item_rej = rn_g0 = rn_le1 = 0
    n_pos = n_nm = n_rn = 0
    by_kind = defaultdict(Counter)  # verdict distribution on TRUE constraints, by kind
    inj_dist = Counter()
    for iid, k in key.items():
        if iid not in out:
            continue
        v = {sid: d["verdict"] for sid, d in out[iid].items()}
        crit = [{"id": sid, "must": True} for sid in k["criteria"]]
        g = grade(crit, v)
        grades[iid] = g
        if k["label"] in ("positive", "near_miss"):
            for sid, meta in k["criteria"].items():
                if not meta["injected"]:
                    by_kind[meta["kind"]][v[sid]] += 1
        if k["label"] == "positive":
            n_pos += 1
            pos_ok += g >= 2
        elif k["label"] == "near_miss":
            n_nm += 1
            inj = next(sid for sid, m in k["criteria"].items() if m["injected"])
            inj_dist[v[inj]] += 1
            nm_inj_rej += v[inj] != "satisfied"
            nm_inj_ns += v[inj] == "not_satisfied"
            nm_item_rej += g < 2
        else:
            n_rn += 1
            rn_g0 += g == 0
            rn_le1 += g <= 1
    res["coverage"] = {"judged": len(grades), "expected": len(key)}
    res["V1_positive_grade>=2"] = wilson(pos_ok, n_pos)
    res["V2a_injected_not_satisfied_verdict"] = wilson(nm_inj_rej, n_nm)
    res["V2a'_injected_explicitly_not_satisfied"] = wilson(nm_inj_ns, n_nm)
    res["V2b_near_miss_grade<2"] = wilson(nm_item_rej, n_nm)
    res["V2c_random_negative_grade0"] = wilson(rn_g0, n_rn)
    res["V2c'_random_negative_grade<=1"] = wilson(rn_le1, n_rn)
    res["injected_verdicts"] = dict(inj_dist)
    res["true_constraint_verdicts_by_kind"] = {
        kind: {**dict(c), "false_violation_rate": round(c["not_satisfied"] / sum(c.values()), 3),
               "unknown_rate": round(c["unknown"] / sum(c.values()), 3)} for kind, c in by_kind.items()}
    res["pass"] = {m: (res[m]["rate"] is not None and res[m]["rate"] >= t) for m, t in THRESH.items()}
    return res, grades


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True)
    ap.add_argument("--dir", default="calibration", help="directory under judging/ (reads items, writes report)")
    ap.add_argument("--items", default="blind_items.jsonl", help="blind items file inside --dir")
    ap.add_argument("--cal", default="judge_calibration.jsonl", help="calibration file under data/")
    ap.add_argument("runs", nargs="+", help="name=path.jsonl")
    args = ap.parse_args()
    global CAL
    CAL = ROOT / "judging" / args.dir
    items = {it["item_id"]: it for it in read_jsonl(CAL / args.items)}
    key = json.loads(Path(args.key).read_text())
    cal = {c["cid"]: c for c in read_jsonl(ROOT / "data" / args.cal)}

    outs, report, all_grades = {}, {}, {}
    for spec in args.runs:
        name, path = spec.split("=", 1)
        outs[name] = {r["item_id"]: r["verdicts"] for r in read_jsonl(path)}
        report[name], all_grades[name] = score_one(items, key, outs[name])

    names = list(outs)
    report["agreement"] = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = outs[names[i]], outs[names[j]]
            common = sorted(set(a) & set(b))
            va = [a[x][s]["verdict"] for x in common for s in sorted(a[x])]
            vb = [b[x][s]["verdict"] for x in common for s in sorted(a[x])]
            ga = [all_grades[names[i]][x] for x in common]
            gb = [all_grades[names[j]][x] for x in common]
            report["agreement"][f"{names[i]}~{names[j]}"] = {
                "items": len(common),
                "criterion_verdict_kappa": kappa(va, vb),
                "criterion_raw_agreement": round(sum(x == y for x, y in zip(va, vb)) / len(va), 3) if va else None,
                "item_relevant_kappa": kappa([g >= 2 for g in ga], [g >= 2 for g in gb]),
                "grade_quadratic_kappa": kappa(ga, gb, "quadratic"),
            }
    (CAL / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))

    # error dump for the primary run (first name)
    prim = names[0]
    lines = [f"# Calibration errors ({prim})\n"]
    for iid, k in key.items():
        if iid not in outs[prim]:
            continue
        v, it, g = outs[prim][iid], items[iid], all_grades[prim][iid]
        crit = {c["id"]: c["text"] for c in it["criteria"]}
        if k["label"] == "positive":
            bad = [s for s in v if v[s]["verdict"] == "not_satisfied"]
            if bad:
                lines.append(f"## FALSE VIOLATION on positive {k['query_from']} (grade {g})")
                lines += [f"- [{k['criteria'][s]['kind']}] {crit[s]}\n  - judge quote: {v[s]['evidence']}" for s in bad]
        elif k["label"] == "near_miss":
            inj = next(s for s, m in k["criteria"].items() if m["injected"])
            if v[inj]["verdict"] != "not_satisfied":
                lines.append(f"## INJECTED judged `{v[inj]['verdict']}` on {k['query_from']} (grade {g})")
                lines.append(f"- constraint: {crit[inj]}\n- judge quote: {v[inj]['evidence']}\n"
                             f"- refuting quote: {cal[k['query_from']]['refuting_quote']}")
        elif g >= 1:
            lines.append(f"## RANDOM NEGATIVE graded {g}: query {k['query_from']} x paper {k['paper_from']}")
    (CAL / "errors.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
