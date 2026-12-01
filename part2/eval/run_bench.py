"""Run the agent on a benchmark sample; one JSON per query, resumable.

  python eval/run_bench.py --bench litsearch --n 100 --mode fast [--concurrency 3]

Sample: seeded random sample of gold/<bench>.jsonl after removing items that were used in Part 1
(`in_part1_queryset`) or in judge calibration (`in_calibration`). The sample is written once to
eval/samples/<bench>-n<N>-s<seed>.json and reused, so fast and diligent see the same queries."""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from paperfinder.agent import find_papers  # noqa: E402
from paperfinder.sources import openalex as oa  # noqa: E402


def load_sample(bench: str, n: int, seed: int, filt: str | None) -> list[dict]:
    """Seed k draws only from items not in any saved sample of a lower seed (same bench/filter), so a test
    sample (seed 1) never overlaps the dev sample (seed 0)."""
    stem = f"{bench}{'-' + filt if filt else ''}"
    path = HERE / "samples" / f"{stem}-n{n}-s{seed}.json"
    gold = {g["qid"]: g for g in map(json.loads, (HERE / "gold" / f"{bench}.jsonl").read_text().splitlines())}
    if path.exists():
        return [gold[q] for q in json.loads(path.read_text())]
    used = {q for j in range(seed) for p in (HERE / "samples").glob(f"{stem}-n*-s{j}.json")
            for q in json.loads(p.read_text())}
    items = [g for g in gold.values() if g["qid"] not in used
             and not g["meta"].get("in_part1_queryset") and not g["meta"].get("in_calibration")]
    if filt:  # e.g. "setting=unmet" for CompLit
        k, v = filt.split("=", 1)
        items = [g for g in items if str(g["meta"].get(k)) == v]
    items = sorted(items, key=lambda g: g["qid"])
    random.Random(seed).shuffle(items)
    items = items[:n]
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps([g["qid"] for g in items], indent=0))
    return items


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", required=True, choices=["litsearch", "sparbench", "complit"])
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--filter", help="meta key=value, e.g. setting=unmet")
    ap.add_argument("--mode", default="fast")
    ap.add_argument("--tag", default="", help="agent version suffix for the run directory, e.g. v2")
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--min-credits", type=int, default=400, help="stop starting queries below this OpenAlex balance")
    a = ap.parse_args()

    items = load_sample(a.bench, a.n, a.seed, a.filter)
    name = f"{a.bench}{'-' + a.filter.replace('=', '_') if a.filter else ''}-{a.mode}"
    name += (f"-s{a.seed}" if a.seed else "") + (f"-{a.tag}" if a.tag else "")
    out_dir = HERE / "runs" / name
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [g for g in items if not (out_dir / f"{g['qid']}.json").exists()]
    print(f"{len(items)} sampled, {len(todo)} to run -> {out_dir}", flush=True)
    sem = asyncio.Semaphore(a.concurrency)
    stop = asyncio.Event()

    async def one(g: dict) -> None:
        async with sem:
            rem = oa.remaining_credits()
            if stop.is_set() or (rem is not None and rem < a.min_credits):
                stop.set()
                return
            t = time.time()
            try:
                res = await find_papers(g["query"], a.mode, top_k=100, keep_pool=True)
            except oa.OutOfBudget:
                stop.set()
                return
            except Exception as e:  # keep the sweep going; the failure is recorded
                print(f"FAIL {g['qid']}: {type(e).__name__}: {e}", flush=True)
                return
            if any(ev["step"] == "channel_error" and "OutOfBudget" in ev.get("error", "") for ev in res.trace):
                stop.set()  # partial retrieval: do not save a degraded run
                return
            (out_dir / f"{g['qid']}.json").write_text(json.dumps(
                {"qid": g["qid"], "bench": a.bench, "gold": g["gold"], "meta": g["meta"], **asdict(res)},
                ensure_ascii=False))
            print(f"ok {g['qid']} {len(res.papers)} papers {time.time() - t:.0f}s credits_left={oa.remaining_credits()}",
                  flush=True)

    await asyncio.gather(*(one(g) for g in todo))
    done = sum(1 for g in items if (out_dir / f"{g['qid']}.json").exists())
    print(f"finished: {done}/{len(items)} saved{' (stopped: OpenAlex budget)' if stop.is_set() else ''}")


if __name__ == "__main__":
    asyncio.run(main())
