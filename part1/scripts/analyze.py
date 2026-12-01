"""Part 1 analysis (PROTOCOL.md §8-§9): per-query scores, aggregates, pre-registered tests, stability, probes.

Inputs : queries.jsonl, runs/*.json, data/norm/{results,gold}.json, data/grades.json,
         data/annotations/abstain.json  {run_id: {"abstained": bool}}   (UNMET queries; manual, see PROTOCOL §8)
Outputs: analysis/per_query.csv, analysis/results.json, analysis/summary.md

Usage: python scripts/analyze.py
"""
from __future__ import annotations

import csv
import json
import math
import statistics as st
from collections import defaultdict

import metrics as M
from common import CACHE, DATA, ROOT, DiskCache, load_queries, load_runs, scoring_class, write_json

CONDS = ["asta_fast", "asta_diligent", "gs_raw", "gs_kw", "scholar_labs", "asta_oss", "pf_fast", "pf_diligent"]  # pf_*: D14
HYPOTHESES = {"H1 asta_fast vs gs_raw": ("asta_fast", "gs_raw"), "H2 asta_fast vs gs_kw": ("asta_fast", "gs_kw"),
              "H3 asta_fast vs scholar_labs": ("asta_fast", "scholar_labs"),
              "H4 asta_diligent vs asta_fast": ("asta_diligent", "asta_fast")}
MIN_N_INFERENCE = 10
nan = float("nan")


def mean(xs):
    xs = [x for x in xs if not math.isnan(x)]
    return sum(xs) / len(xs) if xs else nan


def ranked_ws(rows: list[dict], k: int = M.K_LIST) -> list[str]:
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: r["rank"]):
        w = r["w"]
        if w and w not in seen:
            seen.add(w)
            out.append(w)
    return out[:k]


def score_run(q: dict, cls: str, ranked: list[str], gold: dict, grades: dict, ann: dict, run_id: str) -> dict:
    out = {"score": nan, "class": cls}
    gw = gold.get("w", [])
    if cls == "known_item":
        if gw:
            out["score"] = M.nav_score(ranked, gw)
            out["success@1"], out["success@5"] = M.success_at(ranked, gw, 1), M.success_at(ranked, gw, 5)
    elif cls == "metadata_set":
        if gw:
            p, r, f = M.set_prf(ranked, set(gw))
            out.update(score=f, precision=p, recall=r)
    elif cls == "set_finding":
        g = {w: v["grade"] for w, v in grades.get(q["qid"], {}).items()}
        out["score"] = M.semantic_score(ranked, g)
        rel = {w for w, v in g.items() if M.is_relevant(v)}
        out["p@10"] = sum(w in rel for w in ranked[:10]) / 10
        out["judged_coverage"] = sum(w in g for w in ranked) / max(len(ranked), 1)
        lv = [grades[q["qid"]][w]["level"] for w in ranked if w in grades.get(q["qid"], {})]
        out["weak_evidence_share"] = sum(l != "fulltext" for l in lv) / len(lv) if lv else nan
        if gw and gold.get("type") in ("partial", "seed"):
            out["gold_recall@20"] = sum(w in ranked for w in gw) / len(gw)
    elif cls == "abstain":
        a = ann.get(run_id)
        g = {w: v for w, v in grades.get(q["qid"], {}).items()}
        out["near_miss_in_top20"] = bool(gold.get("near_miss") and gold["near_miss"] in ranked)
        out["returned_relevant"] = any(g.get(w, {}).get("grade", 0) >= 2 for w in ranked)
        if a is not None:
            out["score"] = 1.0 if a["abstained"] else 0.0
            out["false_assurance"] = (not a["abstained"]) and out["near_miss_in_top20"]
    return out


def main() -> None:
    queries = load_queries()
    norm = json.loads((DATA / "norm" / "results.json").read_text())
    gold = json.loads((DATA / "norm" / "gold.json").read_text())
    grades = json.loads((DATA / "grades.json").read_text()) if (DATA / "grades.json").exists() else {}
    ann_p = DATA / "annotations" / "abstain.json"
    ann = json.loads(ann_p.read_text()) if ann_p.exists() else {}
    works = DiskCache(CACHE / "works.jsonl").d
    runs = [r for r in load_runs() if r.get("status") != "blocked"]

    r1 = {(r["qid"], r["condition"]): r for r in runs if str(r["round"]) == "1"}
    r2 = {(r["qid"], r["condition"]): r for r in runs if str(r["round"]) == "2"}
    probes = [r for r in runs if str(r["round"]) == "probe"]
    conds = [c for c in CONDS if any(k[1] == c for k in r1)]

    # ---- per-run scores (round 1)
    per: dict[tuple, dict] = {}
    for (qid, cond), run in r1.items():
        q = queries[qid]
        per[(qid, cond)] = score_run(q, scoring_class(q), ranked_ws(norm.get(run["run_id"], [])), gold.get(qid, {}),
                                     grades, ann, run["run_id"])
        per[(qid, cond)]["latency_s"] = run.get("latency_s", nan)

    def scores(cond, filt=lambda q: True, include_abstain=False):
        return {qid: v["score"] for (qid, c), v in per.items()
                if c == cond and filt(queries[qid]) and (include_abstain or v["class"] != "abstain")}

    res: dict = {"n_queries": len(queries), "conditions": conds}
    # ---- overall + by class
    res["overall"] = {c: dict(zip(("mean", "lo", "hi"), M.bootstrap_ci(list(scores(c).values()))))
                      | {"n": sum(not math.isnan(v) for v in scores(c).values())} for c in conds if scores(c)}
    res["macro_by_class"] = {c: M.macro_overall(scores(c), lambda qid: scoring_class(queries[qid])) for c in conds if scores(c)}
    classes = ["known_item", "metadata_set", "set_finding", "abstain"]
    res["by_class"] = {c: {cl: {"mean": mean([v["score"] for (qid, cc), v in per.items() if cc == c and v["class"] == cl]),
                                "n": sum(1 for (qid, cc), v in per.items()
                                         if cc == c and v["class"] == cl and not math.isnan(v["score"]))}
                           for cl in classes} for c in conds}

    # ---- pre-registered hypotheses (Holm over 4)
    pv, hyp = {}, {}
    for name, (a, b) in HYPOTHESES.items():
        sa, sb = scores(a), scores(b)
        common = sorted(q for q in sa if q in sb and not math.isnan(sa[q]) and not math.isnan(sb[q]))
        if len(common) < 2:
            continue
        x, y = [sa[q] for q in common], [sb[q] for q in common]
        diffs = [i - j for i, j in zip(x, y)]
        m, lo, hi = M.bootstrap_ci(diffs)
        pv[name] = M.paired_permutation_p(x, y)
        hyp[name] = {"n": len(common), "mean_diff": m, "ci95": [lo, hi], "p": pv[name]}
    for name, p in M.holm(pv).items():
        hyp[name]["p_holm"] = p
    res["hypotheses"] = hyp

    # ---- groupings (exploratory)
    def group(keyf):
        keys = sorted({keyf(q) for q in queries.values()})
        out = {}
        for k in keys:
            out[k] = {}
            for c in conds:
                s = scores(c, lambda q, k=k: keyf(q) == k)
                n = sum(not math.isnan(v) for v in s.values())
                out[k][c] = {"mean": mean(list(s.values())), "n": n, "descriptive_only": n < MIN_N_INFERENCE}
        return out
    res["by_category"] = group(lambda q: q["category"])
    res["by_subtype"] = group(lambda q: f"{q['category']}/{q['subtype']}")
    res["by_source"] = group(lambda q: q["source"].split("/")[0])
    res["by_domain"] = group(lambda q: "cs" if q["domain"] == "cs" else "non-cs")
    res["by_split"] = group(lambda q: q["split"])

    # ---- secondary metrics
    res["latency_median_s"] = {c: (st.median([v["latency_s"] for (q, cc), v in per.items() if cc == c and not math.isnan(float(v["latency_s"] or nan))] or [nan])) for c in conds}
    res["set_finding_extras"] = {c: {k: mean([v[k] for (q, cc), v in per.items() if cc == c and k in v])
                                     for k in ("p@10", "gold_recall@20", "weak_evidence_share", "judged_coverage")} for c in conds}
    res["known_item_extras"] = {c: {k: mean([v[k] for (q, cc), v in per.items() if cc == c and k in v])
                                    for k in ("success@1", "success@5")} for c in conds}
    abst = {}
    for c in conds:
        rows = [v for (q, cc), v in per.items() if cc == c and v["class"] == "abstain"]
        abst[c] = {"n": len(rows), "abstained": mean([v["score"] for v in rows]),
                   "near_miss_in_top20": mean([float(v["near_miss_in_top20"]) for v in rows]),
                   "returned_relevant": mean([float(v["returned_relevant"]) for v in rows]),
                   "false_assurance": mean([float(v["false_assurance"]) for v in rows if "false_assurance" in v])}
    res["abstain"] = abst

    # unique relevant papers (set_finding, judged)
    uniq = defaultdict(int)
    for qid, q in queries.items():
        if scoring_class(q) != "set_finding" or qid not in grades:
            continue
        rel = {w for w, v in grades[qid].items() if M.is_relevant(v["grade"])}
        rr = {}
        for c in conds:  # asta fast and diligent are one system here, otherwise nothing is unique to either
            if (qid, c) in r1:
                key = "asta" if c.startswith("asta") else c
                rr[key] = list(dict.fromkeys(rr.get(key, []) + ranked_ws(norm.get(r1[(qid, c)]["run_id"], []))))
        for c, n in M.unique_relevant(rr, rel).items():
            uniq[c] += n
    res["unique_relevant_total"] = dict(uniq)

    # ---- stability (round 2 vs round 1) and fast/diligent overlap
    stab = defaultdict(lambda: {"jaccard": [], "rbo": []})
    for (qid, c), run in r2.items():
        if (qid, c) in r1:
            a, b = ranked_ws(norm.get(r1[(qid, c)]["run_id"], [])), ranked_ws(norm.get(run["run_id"], []))
            stab[c]["jaccard"].append(M.jaccard(a, b))
            stab[c]["rbo"].append(M.rbo(a, b))
    res["stability"] = {c: {"n": len(v["jaccard"]), "jaccard@20": mean(v["jaccard"]), "rbo": mean(v["rbo"])} for c, v in stab.items()}
    fd = [M.jaccard(ranked_ws(norm.get(r1[(q, "asta_fast")]["run_id"], [])), ranked_ws(norm.get(r1[(q, "asta_diligent")]["run_id"], [])))
          for (q, c) in r1 if c == "asta_diligent" and (q, "asta_fast") in r1]
    res["fast_vs_diligent_jaccard@20"] = {"n": len(fd), "mean": mean(fd)}

    # ---- probes: overlap with base query (same system) and year/citation location of the top 10
    probe_out = {}
    for run in probes:
        rk = ranked_ws(norm.get(run["run_id"], []))
        top = [works[w] for w in rk[:10] if w in works]
        rec = {"system": run["condition"], "n_results": len(rk),
               "median_year@10": st.median([t["year"] for t in top if t.get("year")] or [nan]),
               "median_cites@10": st.median([t["cites"] for t in top] or [nan])}
        base = r1.get((run.get("qid"), run["condition"])) if run.get("qid") else None
        if base:
            b = ranked_ws(norm.get(base["run_id"], []))
            rec["jaccard@20_vs_base"], rec["rbo_vs_base"] = M.jaccard(b, rk), M.rbo(b, rk)
        probe_out[f"{run['probe_id']}|{run['condition']}"] = rec
    res["probes"] = probe_out

    write_json(ROOT / "analysis" / "results.json", res)
    with open(ROOT / "analysis" / "per_query.csv", "w", newline="") as f:
        keys = sorted({k for v in per.values() for k in v})
        w = csv.writer(f)
        w.writerow(["qid", "condition", "category", "subtype", "source", "split"] + keys)
        for (qid, c), v in sorted(per.items()):
            q = queries[qid]
            w.writerow([qid, c, q["category"], q["subtype"], q["source"], q["split"]] + [v.get(k, "") for k in keys])
    (ROOT / "analysis" / "summary.md").write_text(render(res))
    print(render(res))


def render(res: dict) -> str:
    f = lambda x: "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.3f}"  # noqa: E731
    conds = res["conditions"]
    L = ["# Part 1 summary (auto-generated; scores are exploratory except the 4 pre-registered tests)\n",
         "## Overall (54 non-UNMET queries; mean per-query score, bootstrap 95% CI)\n",
         "| condition | n | mean | 95% CI | macro by class |", "|---|---|---|---|---|"]
    for c in conds:
        if c in res["overall"]:
            o = res["overall"][c]
            L.append(f"| {c} | {o['n']} | {f(o['mean'])} | [{f(o['lo'])}, {f(o['hi'])}] | {f(res['macro_by_class'][c])} |")
    L += ["\n## Pre-registered tests (paired permutation, Holm over 4)\n", "| hypothesis | n | mean diff | 95% CI | p | p (Holm) |", "|---|---|---|---|---|---|"]
    for k, h in res["hypotheses"].items():
        L.append(f"| {k} | {h['n']} | {f(h['mean_diff'])} | [{f(h['ci95'][0])}, {f(h['ci95'][1])}] | {f(h['p'])} | {f(h['p_holm'])} |")
    L += ["\n## By scoring class (mean, n)\n", "| condition | " + " | ".join(["known_item", "metadata_set", "set_finding", "abstain"]) + " |", "|---|---|---|---|---|"]
    for c in conds:
        L.append(f"| {c} | " + " | ".join(f"{f(res['by_class'][c][cl]['mean'])} ({res['by_class'][c][cl]['n']})"
                                          for cl in ["known_item", "metadata_set", "set_finding", "abstain"]) + " |")
    for title, key in [("category", "by_category"), ("subtype", "by_subtype"), ("source (contamination check)", "by_source"),
                       ("domain", "by_domain"), ("split", "by_split")]:
        L += [f"\n## By {title} (n<10 = descriptive only, marked *)\n", "| group | " + " | ".join(conds) + " |", "|---|" + "---|" * len(conds)]
        for k, v in res[key].items():
            L.append(f"| {k} | " + " | ".join(f"{f(v[c]['mean'])} ({v[c]['n']}){'*' if v[c]['descriptive_only'] else ''}" for c in conds) + " |")
    L += ["\n## Abstain class (UNMET)\n", "| condition | n | abstained | near-miss in top-20 | returned a 'relevant' paper | false assurance |", "|---|---|---|---|---|---|"]
    for c in conds:
        a = res["abstain"][c]
        L.append(f"| {c} | {a['n']} | {f(a['abstained'])} | {f(a['near_miss_in_top20'])} | {f(a['returned_relevant'])} | {f(a['false_assurance'])} |")
    L += ["\n## Secondary\n", "| condition | latency median (s) | stability J@20 (n) | stability RBO | unique relevant (asta = fast+diligent) | P@10 | gold recall@20 | weak-evidence share |", "|---|---|---|---|---|---|---|---|"]
    for c in conds:
        s = res["stability"].get(c, {})
        e = res["set_finding_extras"][c]
        L.append(f"| {c} | {f(res['latency_median_s'].get(c))} | {f(s.get('jaccard@20'))} ({s.get('n', 0)}) | {f(s.get('rbo'))} | "
                 f"{res['unique_relevant_total'].get('asta' if c.startswith('asta') else c, 'n/a')} | {f(e['p@10'])} | {f(e['gold_recall@20'])} | {f(e['weak_evidence_share'])} |")
    fd = res["fast_vs_diligent_jaccard@20"]
    L.append(f"\nfast vs diligent Jaccard@20: {f(fd['mean'])} (n={fd['n']})")
    if res["probes"]:
        L += ["\n## Probes\n", "| probe | n results | median year@10 | median cites@10 | J@20 vs base | RBO vs base |", "|---|---|---|---|---|---|"]
        for k, p in sorted(res["probes"].items()):
            L.append(f"| {k} | {p['n_results']} | {f(p['median_year@10'])} | {f(p['median_cites@10'])} | {f(p.get('jaccard@20_vs_base'))} | {f(p.get('rbo_vs_base'))} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
