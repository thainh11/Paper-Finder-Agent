#!/usr/bin/env bash
# Scheduled runs, resumable (finished queries are skipped; cached calls cost nothing). Priority order:
#  1. Seed-2 CompLit test (EVAL_LOG E5): agent v2.1 retrieval, then verifier v1 and v2 on the same pool.
#  2. v2.1 bug-fix sensitivity on the seed-1 test samples (E4). The analyzer prompt carries the date, so PF_TODAY
#     pins it to the day the s1 v2 runs were made (2026-11-27, local time): unaffected queries replay from cache.
#  3. Finish LitSearch v2 (frozen agent; LitSearch queries carry no years, so the E4 fix does not apply).
# A step that stops on the OpenAlex daily budget is resumed by the next scheduled run.
set -u
cd "$(dirname "$0")/.."
PY=.venv/bin/python
for s in unmet standard; do
  $PY eval/run_bench.py --bench complit --filter setting=$s --n 50 --seed 2 --mode fast --tag v2.1
done
for s in unmet standard; do
  for v in v1 v2; do
    $PY eval/verify_runs.py eval/runs/complit-setting_$s-fast-s2-v2.1 --top-v 10 --verifier $v
  done
done
for s in unmet standard; do
  PF_TODAY=2026-11-27 $PY eval/run_bench.py --bench complit --filter setting=$s --n 50 --seed 1 --mode fast --tag v2.1
  $PY eval/verify_runs.py eval/runs/complit-setting_$s-fast-s1-v2.1 --top-v 10 --verifier v1
done
$PY eval/run_bench.py --bench litsearch --n 100 --mode fast --tag v2
echo "=== seed 2: verifier v1 vs v2 (same pool)"
$PY eval/score_answer.py eval/runs/complit-setting_{unmet,standard}-fast-s2-v2.1+verify eval/runs/complit-setting_{unmet,standard}-fast-s2-v2.1+verify2
echo "=== seed 1: v2.1 sensitivity (verifier v1)"
$PY eval/score_answer.py eval/runs/complit-setting_{unmet,standard}-fast-s1-v2.1+verify
$PY eval/score.py eval/runs/complit-setting_standard-fast-s1-v2 eval/runs/complit-setting_standard-fast-s1-v2.1 eval/runs/complit-setting_standard-fast-s2-v2.1
echo "=== LitSearch"
$PY eval/score.py eval/runs/litsearch-fast eval/runs/litsearch-fast-v2 --paired
$PY eval/score.py eval/runs/litsearch-fast-v2
