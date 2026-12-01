"""Apply the Part 3 stage (paperfinder.verify) offline to saved benchmark runs: same retrieved pool and
same baseline judgements, so baseline vs Part 3 differ only in verification + aggregation + abstention.

  python eval/verify_runs.py eval/runs/complit-setting_unmet-fast [--top-v 10] [--concurrency 3]
  -> eval/runs/complit-setting_unmet-fast+verify/<qid>.json"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from paperfinder.meter import METER, Meter  # noqa: E402
from paperfinder.verify import verify_result  # noqa: E402


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--top-v", type=int, default=10)
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--verifier", choices=["v1", "v2"], default="v1",
                    help="v1 -> <run_dir>+verify (frozen E2 verifier), v2 -> <run_dir>+verify2 (E5)")
    a = ap.parse_args()
    out_dir = a.run_dir.with_name(a.run_dir.name + ("+verify" if a.verifier == "v1" else "+verify2"))
    out_dir.mkdir(exist_ok=True)
    todo = [p for p in sorted(a.run_dir.glob("*.json")) if not (out_dir / p.name).exists()]
    print(f"{len(todo)} to verify -> {out_dir}", flush=True)
    sem = asyncio.Semaphore(a.concurrency)

    async def one(path: Path) -> None:
        async with sem:
            res = json.loads(path.read_text())
            token = METER.set(Meter())
            t = time.monotonic()
            try:
                await verify_result(res, a.top_v, a.verifier)
            except Exception as e:  # recorded, sweep continues
                print(f"FAIL {path.stem}: {type(e).__name__}: {e}", flush=True)
                return
            finally:
                cost = METER.get().as_dict()
                METER.reset(token)
            res["verify_cost"] = cost
            res["verify_latency_s"] = round(time.monotonic() - t, 2)
            (out_dir / path.name).write_text(json.dumps(res, ensure_ascii=False))
            print(f"ok {path.stem} {res['answer']['status']} {res['verify_latency_s']}s", flush=True)

    await asyncio.gather(*(one(p) for p in todo))


if __name__ == "__main__":
    asyncio.run(main())
