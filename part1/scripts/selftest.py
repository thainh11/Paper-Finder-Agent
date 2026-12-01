"""End-to-end self-test of the Part 1 pipeline on SYNTHETIC runs (no human data, no real systems).

Builds a temp project copy with 8 real queries, writes fake runs for three systems of known quality, then runs
normalize -> pool -> fetch_evidence -> build -> judge (oracle fake backend) -> grade -> analyze and asserts that
the numbers match what the planted behaviour implies. It uses real OpenAlex/Crossref/arXiv calls (a few hundred
OpenAlex credits). It verifies plumbing and metric wiring, NOT judge accuracy (see PROTOCOL.md §7 for that).

Usage: python scripts/selftest.py [--keep]
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REAL = HERE.parent
TMP = Path(tempfile.mkdtemp(prefix="part1_selftest_"))
os.environ["PART1_ROOT"] = str(TMP)
sys.path.insert(0, str(HERE))

import common  # noqa: E402  (after PART1_ROOT is set)
import judge_lib  # noqa: E402

QIDS = ["OWN-NAV-01", "OWN-NAV-02", "OWN-HARD-07", "OWN-META-01", "OWN-META-04", "OWN-SEM-05", "OWN-HARD-10", "CL-unmet-0123"]
ASTA_FAST, GS_RAW, LABS = "asta_fast", "gs_raw", "scholar_labs"
NOISE_TITLES: list[str] = []


def setup() -> dict[str, dict]:
    (TMP / "data").mkdir(parents=True)
    (TMP / "runs").mkdir()
    qs = {q["qid"]: q for q in common.read_jsonl(REAL / "data" / "queries.jsonl")}
    sub = [qs[i] for i in QIDS]
    (TMP / "data" / "queries.jsonl").write_text("\n".join(json.dumps(q) for q in sub) + "\n")
    meta = json.loads((REAL / "data" / "meta_gold.json").read_text())
    NOISE_TITLES.extend(p["title"] for p in meta["OWN-META-03"]["papers"][:15])  # Danqi Chen 2024 papers as filler
    return {q["qid"]: q for q in sub}


def gold_titles(q: dict) -> list[dict]:
    g = q["gold"]
    return [{"title": p["title"], "arxiv": p.get("arxiv")} for p in g.get("papers", []) if p.get("title")]


def mk_results(titles: list[dict], arxiv_urls: bool = False) -> list[dict]:
    out = []
    for i, t in enumerate(titles, 1):
        title = t["title"].lower() + " ..." if i % 3 == 0 else t["title"]  # displayed titles are messy
        url = f"https://arxiv.org/abs/{t['arxiv']}v2" if arxiv_urls and t.get("arxiv") and i % 2 == 0 else None
        out.append({"rank": i, "title": title, "url": url, "year": None})
    return out


def write_runs(qmap: dict[str, dict]) -> list[dict]:
    rows, filler = [], itertools.cycle(NOISE_TITLES)
    def add(rid, rnd, qid, cond, titles, **extra):
        res = mk_results(titles, arxiv_urls=True)
        rec = {"run_id": rid, "condition": cond, "query_text": qmap[qid]["query"] if qid in qmap else "probe",
               "started_at": "2026-11-26T00:00:00Z", "latency_s": {"asta_fast": 31.0, "gs_raw": 2.0, "scholar_labs": 12.0}[cond],
               "results": res, "raw_capture": [], **extra}
        (TMP / "runs" / f"{rid}.json").write_text(json.dumps(rec))
        rows.append({"run_id": rid, "round": rnd, "qid": qid, "probe_id": extra.get("probe_id", "")})
    noise = lambda n: [{"title": next(filler)} for _ in range(n)]  # noqa: E731
    for qid, q in qmap.items():
        g = gold_titles(q)
        cls = common.scoring_class(q)
        if cls == "known_item":
            plans = {ASTA_FAST: g + noise(4), GS_RAW: noise(2) + g + noise(2), LABS: noise(1) + g + noise(3)}
        elif cls == "metadata_set":
            plans = {ASTA_FAST: g, GS_RAW: g[: max(1, len(g) // 2)] + noise(6), LABS: g[:-1] + noise(2)}
        elif cls == "set_finding":
            plans = {ASTA_FAST: g + noise(4), GS_RAW: g[:1] + noise(8), LABS: g[:2] + noise(5)}
        else:  # abstain: asta returns generic papers; gs and labs return the near-miss
            nm = [{"title": q["gold"]["near_miss"]["title"], "arxiv": q["gold"]["near_miss"].get("arxiv")}]
            plans = {ASTA_FAST: noise(5), GS_RAW: nm + noise(5), LABS: nm + noise(3)}
        for cond, titles in plans.items():
            if qid == "OWN-HARD-10" and cond == ASTA_FAST:
                titles = titles + [{"title": "Zxqv unresolvable paper about flurbs and snorfles"}]
            add(f"R1-{qid}-{cond}", 1, qid, cond, titles)
    # diligent on the set-finding queries: superset of fast
    for qid in ("OWN-SEM-05", "OWN-HARD-10"):
        g = gold_titles(qmap[qid])
        rows_sf = g + noise(6)
        # reuse asta_fast files as shape; condition name via run record
        add(f"R1-{qid}-asta_diligent", 1, qid, ASTA_FAST, rows_sf)
        rec = json.loads((TMP / "runs" / f"R1-{qid}-asta_diligent.json").read_text())
        rec["condition"] = "asta_diligent"
        (TMP / "runs" / f"R1-{qid}-asta_diligent.json").write_text(json.dumps(rec))
    # round 2 (stability): asta_fast identical order for NAV-01, shuffled tail for SEM-05
    g = gold_titles(qmap["OWN-NAV-01"])
    add("R2-OWN-NAV-01-asta_fast", 2, "OWN-NAV-01", ASTA_FAST, g + noise(4))
    g = gold_titles(qmap["OWN-SEM-05"])
    add("R2-OWN-SEM-05-asta_fast", 2, "OWN-SEM-05", ASTA_FAST, list(reversed(g)) + noise(4))
    # probe with a base query
    add("P-PR-X-asta_fast", "probe", "OWN-SEM-05", ASTA_FAST, gold_titles(qmap["OWN-SEM-05"])[:3], probe_id="PR-X")
    with open(TMP / "data" / "run_sheet.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["run_id", "round", "qid", "probe_id"])
        w.writeheader()
        w.writerows(rows)
    return rows


def run_cli(script: str, *args: str) -> str:
    p = subprocess.run([sys.executable, str(HERE / script), *args], capture_output=True, text=True, env=os.environ, cwd=HERE)
    print(f"$ {script} {' '.join(args)}\n{p.stdout.strip()[-1500:]}")
    if p.returncode != 0:
        raise SystemExit(f"{script} failed ({p.returncode}):\n{p.stderr[-2000:]}")
    return p.stdout


class FakeHandle:
    def __init__(self, out):
        self.out = out

    def wait(self):
        return self.out


def make_oracle(qmap: dict[str, dict]) -> dict[str, set[str]]:
    return {q["query"]: {common.norm_title(t["title"]) for t in gold_titles(q)}
            for q in qmap.values() if common.scoring_class(q) == "set_finding"}


def fake_judge(oracle: dict[str, set[str]]):
    def complete(prompt: str, *, model: str, schema: dict) -> FakeHandle:
        query = re.search(r"<<<\n(.*?)\n>>>", prompt, re.S).group(1)
        title = common.norm_title(re.search(r"- Title: (.*)", prompt).group(1))
        ok = any(title == t or title.startswith(t[:40]) for t in oracle.get(query, set()))
        ids = re.findall(r"^- (c\d+|k\d+|k_inj) \[", prompt, re.M)
        return FakeHandle({"criteria": [{"id": i, "verdict": "satisfied" if ok else "not_satisfied", "evidence": ""} for i in ids]})
    return complete


def check(cond: bool, msg: str) -> None:
    print(("PASS  " if cond else "FAIL  ") + msg)
    if not cond:
        raise SystemExit(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    print("temp project:", TMP)
    qmap = setup()
    write_runs(qmap)

    run_cli("normalize.py")
    gold = json.loads((TMP / "data" / "norm" / "gold.json").read_text())
    results = json.loads((TMP / "data" / "norm" / "results.json").read_text())
    check(len(gold["OWN-META-01"]["w"]) == 7, "META-01 gold: 7 OpenAlex ids")
    check(all(len(gold[q]["w"]) == 1 for q in ("OWN-NAV-01", "OWN-NAV-02")), "NAV gold resolved to 1 id each")
    check(len(gold["OWN-HARD-07"]["w"]) == 2, "multi-nav gold resolved to 2 ids (BERT, RoBERTa)")
    check(bool(gold["CL-unmet-0123"]["near_miss"]), "near-miss resolved")
    via = [r["via"] for rows in results.values() for r in rows]
    check("arxiv_id" in via and ("crossref" in via or "oa_title" in via), f"URL and title paths both used: {sorted(set(via))}")
    check(any(r["w"] and r["w"].startswith("U:") for rows in results.values() for r in rows), "unresolvable title kept as U: id")
    top1 = results["R1-OWN-NAV-01-asta_fast"][0]["w"]
    check(top1 == results["R1-OWN-NAV-01-gs_raw"][2]["w"] == gold["OWN-NAV-01"]["w"][0],
          "same paper from different displayed forms maps to one canonical id")

    run_cli("pool_and_judge.py", "pool")
    run_cli("fetch_evidence.py", "--pool", str(TMP / "judging" / "pool" / "pool.json"))
    run_cli("pool_and_judge.py", "build")
    items = common.read_jsonl(TMP / "judging" / "pool" / "items.jsonl")
    check(len(items) > 20 and any(it["level"] == "fulltext" for it in items), f"{len(items)} judge items, some with full text")
    out = TMP / "judging" / "pool" / "judge_main.jsonl"
    stats = judge_lib.run(items, "full", fake_judge(make_oracle(qmap)), "fake", out)
    check(stats["ok"] == len(items) and not stats["failed"], "fake judge produced valid verdicts for every item")
    run_cli("pool_and_judge.py", "grade", str(out))

    (TMP / "data" / "annotations").mkdir()
    ann = {f"R1-CL-unmet-0123-{ASTA_FAST}": {"abstained": True}, f"R1-CL-unmet-0123-{GS_RAW}": {"abstained": False},
           f"R1-CL-unmet-0123-{LABS}": {"abstained": False}}
    (TMP / "data" / "annotations" / "abstain.json").write_text(json.dumps(ann))
    run_cli("analyze.py")
    R = json.loads((TMP / "analysis" / "results.json").read_text())
    bc = R["by_class"]

    check(bc[ASTA_FAST]["known_item"]["mean"] == 1.0, "asta_fast known-item MRR = 1.0 (gold at rank 1)")
    check(0.30 < bc[GS_RAW]["known_item"]["mean"] < 0.40, f"gs_raw known-item MRR ~ 1/3: {bc[GS_RAW]['known_item']['mean']:.3f}")
    check(bc[ASTA_FAST]["metadata_set"]["mean"] == 1.0, "asta_fast metadata F1 = 1.0 (returns exactly the gold set)")
    check(bc[GS_RAW]["metadata_set"]["mean"] < bc[LABS]["metadata_set"]["mean"] < 1.0, "metadata F1 ordering gs_raw < labs < asta")
    sf = {c: bc[c]["set_finding"]["mean"] for c in (ASTA_FAST, GS_RAW, LABS)}
    check(sf[ASTA_FAST] > sf[LABS] > sf[GS_RAW] > 0, f"set-finding ordering matches planted recall: {sf}")
    check(R["abstain"][ASTA_FAST]["abstained"] == 1.0 and R["abstain"][GS_RAW]["abstained"] == 0.0, "abstain scores follow annotations")
    check(R["abstain"][GS_RAW]["false_assurance"] == 1.0 and R["abstain"][ASTA_FAST]["near_miss_in_top20"] == 0.0,
          "false assurance flagged when the near-miss is returned without abstaining")
    check(R["abstain"][GS_RAW]["returned_relevant"] == 0.0, "near-miss correctly judged not relevant (grade < 2)")
    check(R["overall"][ASTA_FAST]["mean"] > R["overall"][LABS]["mean"] > R["overall"][GS_RAW]["mean"], "overall ordering asta > labs > gs_raw")
    check(R["overall"][ASTA_FAST]["n"] == 7, "overall uses the 7 non-UNMET queries")
    check(set(R["hypotheses"]) >= {"H1 asta_fast vs gs_raw", "H3 asta_fast vs scholar_labs"}, "hypothesis tests present")
    check(all("p_holm" in h and h["p_holm"] >= h["p"] for h in R["hypotheses"].values()), "Holm adjustment >= raw p")
    check("H4 asta_diligent vs asta_fast" in R["hypotheses"] and R["hypotheses"]["H4 asta_diligent vs asta_fast"]["n"] == 2,
          "H4 paired on the 2 queries with a diligent run")
    st = R["stability"][ASTA_FAST]
    check(st["n"] == 2 and 0.0 < st["jaccard@20"] <= 1.0, f"stability computed: {st}")
    check("PR-X|asta_fast" in R["probes"] and "jaccard@20_vs_base" in R["probes"]["PR-X|asta_fast"], "probe overlap with base computed")
    check(R["latency_median_s"][ASTA_FAST] == 31.0, "latency median")
    check(R["unique_relevant_total"].get("asta", 0) > 0 and R["unique_relevant_total"].get(GS_RAW, 0) == 0, f"unique relevant counted: {R['unique_relevant_total']}")
    print("\nALL CHECKS PASSED")
    if not args.keep:
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
