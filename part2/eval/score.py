"""Score benchmark runs against gold.

  python eval/score.py eval/runs/litsearch-fast [eval/runs/litsearch-diligent ...] [--paired]

Per query: rank of each gold paper in the returned list (level >= 1, ranked), whether it was in the
candidate pool at all (retrieval) and how the judge labelled it. A paper matches a gold paper when
an OpenAlex id, DOI or arXiv id coincide, or the normalised titles have similarity >= 0.93.
With --paired, only queries present in every run directory are scored."""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics as st
from difflib import SequenceMatcher
from pathlib import Path

KS = (5, 20, 100)


def nt(t: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def matches(p: dict, g: dict) -> bool:
    if p.get("openalex") and p["openalex"] in (g.get("openalex") or []):
        return True
    if p.get("doi") and g.get("doi") and p["doi"].lower() == g["doi"].lower():
        return True
    if p.get("arxiv") and g.get("arxiv") and p["arxiv"].split("v")[0] == g["arxiv"]:
        return True
    a, b = nt(p.get("title")), nt(g.get("title"))
    return bool(a and b) and (a == b or SequenceMatcher(None, a, b).ratio() >= 0.93)


def score_run(r: dict) -> dict:
    gold = r["gold"]
    ranks, in_pool, gold_levels = [], 0, []
    for g in gold:
        rank = next((i for i, p in enumerate(r["papers"], 1) if matches(p, g)), None)
        ranks.append(rank)
        hit = next((p for p in r.get("pool") or [] if matches(p, g)), None)
        in_pool += hit is not None
        gold_levels.append(None if hit is None else hit.get("level"))
    n = max(len(gold), 1)
    row = {f"R@{k}": sum(1 for x in ranks if x and x <= k) / n for k in KS}
    row.update({f"S@{k}": float(any(x and x <= k for x in ranks)) for k in KS})
    row["pool_recall"] = in_pool / n
    row["judged_recall"] = sum(1 for lv in gold_levels if lv is not None) / n
    row["gold_levels"] = gold_levels
    row["any_perfect"] = float(any(p["level"] == 3 for p in r["papers"]))
    row["returned"] = len(r["papers"])
    row["latency_s"] = r["latency_s"]
    row.update({k: r["cost"][k] + (r["cost"].get("llm_cached", 0) if k == "llm_calls" else 0)
                for k in ("llm_calls", "prompt_tokens", "completion_tokens", "openalex_credits")})
    return row


def boot_ci(xs: list[float], b: int = 2000, seed: int = 0) -> tuple[float, float]:
    if len(xs) < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    ms = sorted(st.mean(rng.choices(xs, k=len(xs))) for _ in range(b))
    return ms[int(0.025 * b)], ms[int(0.975 * b) - 1]


def load(d: Path) -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text()) for p in sorted(d.glob("*.json"))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+", type=Path)
    ap.add_argument("--paired", action="store_true")
    ap.add_argument("--json", type=Path, help="write per-query rows here")
    a = ap.parse_args()
    runs = {d.name: load(d) for d in a.dirs}
    qids = set.intersection(*(set(r) for r in runs.values())) if a.paired else None
    cols = [f"R@{k}" for k in KS] + ["S@20", "pool_recall", "judged_recall", "any_perfect"]
    print("| run | n | " + " | ".join(cols) + " | latency s | LLM calls | tokens in/out | OA credits |")
    print("|---" * (len(cols) + 6) + "|")
    dump = {}
    for name, rs in runs.items():
        rows = {q: score_run(r) for q, r in rs.items() if not qids or q in qids}
        rows = {q: v for q, v in rows.items() if rs[q]["gold"]}  # unanswerable items are scored elsewhere
        dump[name] = rows
        if not rows:
            continue
        cells = []
        for c in cols:
            xs = [v[c] for v in rows.values()]
            lo, hi = boot_ci(xs)
            cells.append(f"{st.mean(xs):.3f} [{lo:.2f}, {hi:.2f}]" if c in ("R@20", "R@100") else f"{st.mean(xs):.3f}")
        med = lambda k: st.median(v[k] for v in rows.values())  # noqa: E731
        print(f"| {name} | {len(rows)} | " + " | ".join(cells) +
              f" | {med('latency_s'):.0f} | {med('llm_calls'):.0f} | {med('prompt_tokens') / 1e3:.0f}k/"
              f"{med('completion_tokens') / 1e3:.1f}k | {med('openalex_credits'):.0f} |")
    print("\nlatency, LLM calls, tokens and credits are medians per query; R@k is mean recall of gold in the top-k "
          "returned papers with 95% bootstrap CI; S@20 = any gold in top 20; pool_recall = gold anywhere among "
          "retrieved candidates; any_perfect = query has >= 1 paper judged perfectly relevant.")
    if a.json:
        a.json.write_text(json.dumps(dump, indent=1))


if __name__ == "__main__":
    main()
