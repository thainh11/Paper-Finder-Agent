#!/usr/bin/env bash
# Frozen test runs for agent v2 + Part 3 (EVAL_LOG.md E2). Resumable: rerun after the next OpenAlex
# reset if a step stops on the daily budget. Order = priority.
set -u
cd "$(dirname "$0")/.."
PY=.venv/bin/python
for s in unmet standard; do
  $PY eval/run_bench.py --bench complit --filter setting=$s --n 50 --seed 1 --mode fast --tag v2
done
for s in unmet standard; do
  $PY eval/verify_runs.py eval/runs/complit-setting_$s-fast-s1-v2 --top-v 10
done
$PY eval/run_bench.py --bench litsearch --n 100 --mode fast --tag v2
$PY eval/score_answer.py eval/runs/complit-setting_unmet-fast-s1-v2+verify eval/runs/complit-setting_standard-fast-s1-v2+verify
$PY eval/score.py eval/runs/litsearch-fast eval/runs/litsearch-fast-v2 --paired
$PY eval/score.py eval/runs/complit-setting_standard-fast-s1-v2
