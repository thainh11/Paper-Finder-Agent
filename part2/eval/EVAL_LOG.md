# Part 2/3 evaluation log

Every change made after looking at benchmark results is recorded here with the data it was based on.
Samples are fixed by `run_bench.py` (`eval/samples/<bench>-n<N>-s<seed>.json`); items used in Part 1
or in judge calibration are excluded.

## Splits

| Sample | Role | Status |
|---|---|---|
| LitSearch n100 s0 | test for agent v1 (no tuning on it) | 76/100 fast runs saved 2026-11-26; stopped by the OpenAlex daily budget |
| CompLit standard n50 s0 | **dev**: used to diagnose v1 retrieval (E1) | 50/50 fast, agent v1 |
| CompLit unmet n50 s0 | **dev** for Part 3 policies | 50/50 fast, agent v1 |
| CompLit standard / unmet n50 **s1** | test for v2 + Part 3; run after all changes are frozen | not run |

## Changes

### E1 (2026-11-26): retrieval for "specific" intent (agent v1 -> v2)

- **Observed on CompLit standard dev (v1):** the analyzer labels 44/50 descriptive queries as `specific`. For those,
  v1 ran only a title lookup on the LLM's title guess plus keyword and semantic search on the raw query, and judged 20 papers.
  The target was in the candidate pool for 15/44 `specific` queries versus 6/6 `set` queries.
  Overall R@20 was 0.32 and pool recall 0.42.
- **Change:** `specific` now runs the title lookup, a semantic search on the raw query, and the full `set` retrieval
  (all keyword and semantic queries plus arXiv). It judges the same number of papers as `set` (`judge_initial`).
- **Cost:** about 80 OpenAlex credits per query instead of about 30.
- **LitSearch v1 runs** are not affected for `set` queries.
  LitSearch numbers for v2 must come from a rerun, which will be served from cache wherever the queries coincide.

### E2 (2026-11-26): Part 3 on CompLit dev (agent v1, fast, top-V = 10)

All policies share one pool and one set of baseline judgements (`verify_runs.py` + `score_answer.py`).
"Target" means the gold paper (standard) or CompLit's near-miss (unmet).

| set | policy | accuracy | accuracy when the target is in the baseline top 20 |
|---|---|---|---|
| standard (n=50) | always answer top-1 | 0.24 | 12/16 |
| standard | Asta rule: answer only if "perfectly relevant" | 0.04 | n/a |
| standard | **verified** (Part 3) | 0.12 | 6/16 |
| standard | not_refuted (answer the top paper whose status is verified or uncertain) | 0.24 | 12/16 |
| unmet (n=50) | always | 0.36 | 0/22 |
| unmet | Asta rule | 1.00 (abstains everywhere) | n/a |
| unmet | **verified** | 0.88 | 17/22 |
| unmet | not_refuted | 0.60 | 6/22 |

Readings:
- Retrieval dominates v1. The target reached the top 20 for only 16/50 standard queries and 22/50 unmet queries (see E1).
  Unmet accuracy without that condition overstates abstention, because the agent abstains easily when it found nothing close.
  **Report the conditional column as the main Part 3 number.**
- Cost of the gate on answerable queries: 7 gold targets end up `uncertain`, almost always one `unknown` criterion
  about a detail the text does not state. Five unmet near-misses look the same.
  With this evidence "unknown" does not separate the two, so **unknown is not treated as a failure.**
  The UI shows such papers as "unverified" and keeps them, ranked after verified ones.
- 2/16 gold targets were wrongly refuted. 4/22 near-misses were wrongly verified: 3 `figure_claim_reversal` and 1 `table_value_swap`.
  Both are claims about a figure or table that the text extraction does not carry.
- Asta's rule never answers here: no paper is "perfectly relevant" on every criterion when there are 3-4 criteria.

**Frozen before the test runs (s1):**
- Agent v2 = v1 + E1.
- Part 3 primary policy = `verified`; secondary operating point = `not_refuted`.
- top-V = 10 (fast); verifier prompt and full-text limit (12k words) unchanged.
- Test = CompLit standard n50 s1 + unmet n50 s1, fast. LitSearch is rerun with v2 on the same s0 sample, which v1 never tuned on.

**2026-11-26, presentation-only change in `verify.build_answer`:** when no paper was checked (`checked == 0`: empty pool, nothing judged
relevant, or retrieval failed) the answer status is now `unchecked` instead of `none`, with no coverage claim, gaps or near-misses.
The UI shows an empty-state or retrieval-failure message instead of an abstention. Scoring is unchanged: `score_answer.py` treats every
status other than `found` as an abstention, so the frozen policies (E2) give the same numbers. Saved runs keep their original `none`.
Context: in the 100 saved CompLit dev answers, 44 had `checked == 0` (all of them with an empty paper list), which is why the conditional
column ("target in baseline top 20") is the one to report. Separate finding: in 23 of those 100 runs the `sem:q` channel (OpenAlex
`search.semantic` on the whole raw query) failed with HTTP 400, 31 failed channel calls in total; not fixed, to keep the frozen agent v2.

### E3 (2026-11-27): test results, agent v2 + frozen Part 3 (no changes after this point)

Run by `eval/run_test_v2.sh` at 00:10 UTC; log `eval/test_v2.log`.
The CompLit test samples (s1) are disjoint from dev (s0) by construction.
LitSearch v2 stopped at 49/100 on the OpenAlex budget; the remaining 51 are scheduled for 2026-11-28 00:10 UTC (`eval/litsearch_v2_rest.log`).

**CompLit test (n = 50 + 50).** Every policy uses one shared pool.

| policy | standard: correct | standard, target in top 20 | unmet: correct abstention | unmet, target in top 20 | balanced accuracy [95% CI] |
|---|---|---|---|---|---|
| always answer top-1 | 0.36 | 18/27 | 0.40 | 0/24 | 0.38 [0.29, 0.47] |
| "perfectly relevant" rule (Asta-like; our judge) | 0.02 | 1/27 | 0.98 | 23/24 | 0.50 [0.47, 0.53] |
| **verified (Part 3, primary)** | 0.22 | 11/27 | **0.90** | **19/24** | **0.56 [0.49, 0.63]** |
| not_refuted (Part 3, secondary) | 0.38 | 19/27 | 0.56 | 8/24 | 0.47 [0.37, 0.57] |

- **Exact McNemar tests**, over all 100 test queries:
  - `verified` vs `always`: 28 vs 10 discordant pairs, p = 0.005.
  - `verified` vs the "perfectly relevant" rule: 10 vs 4, p = 0.18.
  - `verified` vs `not_refuted`: 18 vs 9, p = 0.12.
  - Restricting to queries whose target is in the top 20, `verified` vs `always`: 22 vs 10, p = 0.05.
- The "perfectly relevant" rule is a corner solution. It abstains on 94% of answerable queries.
  `verified` is the only policy that both answers (11/27) and abstains (19/24) at useful rates.
- **Dev → test consistency:**
  - Unmet, conditional: 17/22 on dev, 19/24 on test.
  - Standard, conditional: 6/16 on dev, 11/27 on test.

**Error analysis, test set.**
- *Unmet near-misses wrongly verified (5/24).* All are `figure_claim_reversal`.
  - 3/5: the analyzer dropped the injected constraint (no criterion represents it): unmet-0022, unmet-0053, unmet-0108.
  - 2/5: the verifier marked the criterion "satisfied", yet its own verbatim quote states the opposite (unmet-0027: 600 and 3000 swapped; unmet-0285: "approximates well with ν = 0.01, but not with ν = 0.001"). The quote check confirms that the quote exists, not that it supports the verdict.
- *Answerable gold refuted (3).*
  - 2 were refuted on a numeric or design detail where the criterion was stricter than the paper (Qwen-7B architecture; a data-scale criterion).
  - 1 was refuted on evaluation-split wording.
- *Answerable gold `uncertain` (12).* 8 have one or two `unknown` criteria and 4 have one `partial` criterion. "Unknown" is the main cost of the gate.
- *A verified paper answered that is not the gold (5).*
  - 2: the gold was not retrieved.
  - 2: the gold was `uncertain` and another paper verified.
  - 1: the gold was verified at baseline rank 5 but another verified paper ranked first.
  - CompLit assumes a unique answer; our criteria are looser than CompLit's constraint list.
- *Evidence.* Full text was available for 160/216 checked papers on standard and 89/157 on unmet. The rest fall back to the abstract.
- *Cost.* Verification adds a median 26 s (unmet) and 61 s (standard) to a 103 s fast search, plus ≤ 10 LLM calls with up to 12k-word inputs.
  Search latency rose from 58 s (v1) to 103 s (v2), because "specific" queries now run every channel.
  Latencies include cache hits for OpenAlex/LLM responses shared with earlier runs, so treat them as indicative only.

**Agent v2 retrieval.**
- CompLit standard s1: R@20 = 0.54 [0.40, 0.68] and pool recall 0.82. On dev s0 with v1 these were 0.32 and 0.42. The samples differ, so this is indicative only.
- LitSearch, paired on the 49 queries that both versions ran:
  - R@20 0.592 → 0.653; pool recall 0.765 → 0.837.
  - S@20: v2 is better on 5 queries and worse on 2 (McNemar p = 0.45).
  - The change only affects the 15/49 queries labelled `specific`.
- The Part 1 `pf_*` runs are `set` intent, so v1 and v2 behave identically on them.

### E4 (2026-11-27, after the test): OpenAlex semantic search silently failed whenever a year was extracted

- **Symptom.** In 24/50 CompLit standard s1 runs and 3/50 unmet s1 runs, every `sem:*` channel returned HTTP 400.
- **Cause.** The analyzer extracted a year range, and `semantic_search` sent `from_publication_date`/`to_publication_date` filters. OpenAlex rejects these for `search.semantic` ("Filter 'from_publication_date' is not supported with semantic search"). It accepts `publication_year`.
- **Scope.** The failures match the runs with a year filter one to one. Affected runs:
  - the same channels on dev: 21/50 standard and 2/50 unmet;
  - none on LitSearch (its queries carry no years);
  - none in the Part 1 `pf_*` runs.
  The earlier note (E2 addendum) that blamed the long raw query (`sem:q`) was wrong.
- **Fix (agent v2.1).** `semantic_search` now sends `publication_year:a-b`, `>a-1` or `<b+1`. Checked live on three ranges. Keyword search, which accepts the date filters, is unchanged, so its cache stays valid.
- **Reporting.** The frozen v2 numbers (E3) remain the primary test result.
  - Part 3 compares policies on the same pool, so the bug hurts every policy equally. It mostly lowers the share of queries whose target reaches the top 20, which is why the conditional column is the one to report.
  - A bug-fix sensitivity run (v2.1) on the same s1 samples is part of `eval/run_v21.sh`, scheduled 2026-11-28 00:10 UTC (log `eval/run_v21.log`). It runs after the seed-2 test (E5) and before the LitSearch completion. Unaffected queries replay from cache.
  - Its result is reported as "v2.1, after a bug fix found on test", not as the primary result.

### E5 (2026-11-27): verifier v2, the two improvements from the E3 error analysis; developed on dev s0, tested on a new seed 2

The s1 test set motivated these changes (E3 error analysis), so s1 can no longer test them. They were developed on dev s0
only, frozen, and will be measured on **CompLit seed 2**: 50 standard + 50 unmet queries, disjoint from s0 and s1 (checked: overlap 0).

**Changes** (`verify.py`; v1 is kept and selectable for the paired comparison):
- (a) **Requirement checklist.** One extra LLM call per query extracts every explicit, checkable requirement of the request
  (values, settings, named methods and datasets, result claims; 1–8 items; on dev about 6 items vs 3–4 retrieval criteria).
  Verification checks this checklist instead of the retrieval criteria. Retrieval, judging and ranking are unchanged.
- (b) **Quote-support check.** One extra LLM call per checked paper re-reads each decisive verdict's quote on its own.
  A "satisfied" whose quote shows the opposite becomes "not_satisfied".
- (c) **Answer tier.** The agent answers with the first paper, in baseline order, that has no refuted requirement and at
  most one requirement left open (status `likely`) or none (`verified`).

**Dev iterations, recorded in full (s0, target in top 20; standard /16, unmet /22).** All rows share the same verifier
v2 verdicts; rows differ only in the support rule and the answer rule.

| verifier | support-check rule | answer rule | standard | unmet | balanced |
|---|---|---|---|---|---|
| v1 (frozen E2) | none | all satisfied | 6 | 17 | 0.574 |
| v1 | none | at most 1 open | 11 | 13 | 0.639 |
| v2, first version | quotes that do not settle a verdict also become unknown | all satisfied | 2 | 22 | 0.562 |
| v2, first version | same | no refutation | 13 | 6 | 0.543 |
| v2 | none | at most 1 open | 8 | 17 | 0.636 |
| v2 | contradictions only | all satisfied | 3 | 21 | 0.571 |
| **v2 (frozen)** | **contradictions only** | **at most 1 open** | **8** | **18** | **0.659** |
| v2 | contradictions only | no refutation | 13 | 11 | 0.656 |

- The first version (strict support rule) over-abstained. On gold papers its support check turned 15 correct "satisfied"
  verdicts into "unknown" because the quote did not settle them, so it was dropped.
- With 6–8 requirements, "all satisfied" is too strict. That is why the answer rule allows one open requirement.
- Choosing between rules on n = 16 / 22 is noisy: the top three rows are within one query of each other. Seed 2 decides.

**Frozen for seed 2:**
- agent v2.1 (E4 fix);
- verifier v2 as above, top-V = 10;
- primary comparison: `answer` (v2) vs `verified` (v1) on the same pool, conditional on the target being in the top 20; balanced accuracy over both sets; exact McNemar test.

Runs: `eval/run_v21.sh`, scheduled 2026-11-28 and 2026-11-29 00:10 UTC (services `pf-run-v21`, `pf-run-day2`).
Seed 2 retrieval costs about 8,000 credits, so the two scheduled runs share it with the E4 sensitivity run and the LitSearch completion.
Verifier v2 is now the default for the agent, the CLI and the UI.

### E6 (2026-11-27): LangGraph + LangChain refactor (no behaviour change) and date pin for the s1 sensitivity run

**Change.** `agent.py` now runs the same workflow as a LangGraph `StateGraph` (analyze, retrieve, judge, expand, rank,
verify, finish; conditional edges for the diligent rounds and verify). `llm.py` calls the model through LangChain
`ChatOpenAI` instead of the `openai` client. Prompts, parameters, cache keys, ranking and the trace format are unchanged.
The seed-2 runs of E5 (scheduled 2026-11-28/29) use this code.

**Equivalence checks**, run before the scheduled runs. Old and new code both replay from cache only: any network call
raises, and the analyzer date is pinned.
- LitSearch v2 (49 saved queries, fast): old and new outputs are byte-identical (`papers`, `pool`, `analysis`, trace
  without timestamps, cost).
- Part 1 diligent runs OWN-HARD-03 and OWN-HARD-04: byte-identical, covering the expand → judge loop and the stop when
  an expansion adds no papers.
- One fresh diligent + verify query, run live on the old code and then replayed on the new code: same papers, order,
  answer and trace. The only differences are `sim` values, by up to 1e-4. Expansion channels failed in both runs
  because OpenAlex credits were exhausted (160 left).
- `ChatOpenAI` vs the `openai` client on 8 live analyzer calls, run sequentially: identical outputs (8/8) and identical
  prompt-token counts.

**Two findings about replaying from cache** (they apply to both old and new code):
- Replayed `sim` values differ from a fresh run by up to 1e-4, because the embedding cache stores float16. This can swap
  tied papers in the ranking. Compare replays with replays, not with the saved files.
- At temperature 0 the vLLM endpoint is not reproducible: only 1 of 8 live analyzer calls matched the cached output.
  This holds for both clients. A run therefore matches an earlier run only through cache hits.

**Date pin.** The analyzer prompt contains "Today is <local date>", and that date is part of the LLM cache key. Before
this change, the E4 sensitivity run on 2026-11-28 would have re-analysed all 100 s1 queries rather than replaying them,
mixing the year-filter fix with LLM re-sampling.
- `PF_TODAY` (config) now pins the date.
- `eval/run_v21.sh` sets `PF_TODAY=2026-11-27`, the day the s1 v2 runs were made, for the s1 v2.1 runs.
- Checked: all 100 s1 analyzer calls are in the cache under that date.
- Seed 2 and LitSearch use the current date as before.

### E7 (2026-11-30): results of the scheduled runs (28–29/11): seed-2 test, s1 sensitivity, LitSearch complete

All steps of `eval/run_v21.sh` finished over the two scheduled days (logs `eval/run_v21.log`, `eval/run_v21_day2.log`).

**Refactor regression found (E6 said "no behaviour change").**
- Verifier v2 failed on 2/100 seed-2 queries (unmet-0155, standard-0004) with `openai.LengthFinishReasonError`.
- Cause: when a JSON reply hits `max_tokens`, LangChain's `ChatOpenAI` raises this error. The plain `openai` client returned the truncated text instead, so `chat_json` used to retry and finally raise `LLMError`, which the verifier handles.
- Fix in `llm.py`: the length error is treated like any unparsable reply (retry, then `LLMError`), restoring the pre-E6 behaviour.
- The two queries were re-verified after the fix. No search run failed, and no other verification was affected (the error aborted the whole query, so it could not pass silently).

**Seed-2 test (fresh, n = 50 + 50; agent v2.1; verifier v1 and v2 on the same pool).** The target was in the baseline top 20 for 32/50 standard and 30/50 unmet queries.

| policy | standard, target in top 20 | unmet, target in top 20 | balanced, all 100 [95% CI] |
|---|---|---|---|
| always answer top-1 | 19/32 | 0/30 | 0.28 [0.19, 0.36] |
| "perfectly relevant" rule | 2/32 | 30/30 | 0.52 [0.50, 0.55] |
| v1 `verified` (E2 policy) | 13/32 | 27/30 | 0.60 [0.53, 0.67] |
| **v2 `answer` (E5 policy, primary)** | **14/32** | **28/30** | **0.62 [0.55, 0.69]** |
| v2 `verified` only | 7/32 | 30/30 | 0.57 [0.53, 0.62] |
| v2 not_refuted | 20/32 | 11/30 | 0.45 [0.36, 0.55] |

Exact McNemar tests, all 100 queries:
- **v2 vs v1** (the E5 improvements): 8 vs 6 discordant, p = 0.79. Standard 6 vs 5, unmet 2 vs 1. **No detectable difference.**
- v2 vs always: 42 vs 8, p < 0.001. v1 vs always: 40 vs 8, p < 0.001.
- v2 vs the "perfectly relevant" rule: 12 vs 2, p = 0.013. v1 vs that rule: 11 vs 3, p = 0.057.

Readings:
- **Verification itself replicates on a fresh sample.** The decisive effect is the non-compensatory, full-text answer/abstain stage:
  - correct abstentions on unmet near-misses: 0/30 (always) vs 27/30 (v1) and 28/30 (v2);
  - correct answers on standard: 13–14 of 32.
- **The E5 improvements are directionally positive but not significant.** v2 makes one fewer false verification on unmet (2/30 vs 3/30) and gives one more correct answer on standard. Their rationale (dropped constraints, contradicting quotes) stands; their measured effect is within noise at n = 100.
- v2 names the near-miss in fewer abstentions (6/50 vs 9/50). Its longer checklist leaves more papers with two or more open items, so fewer papers qualify as "all but one".
- Cost: verification adds a median 54–74 s for v1 and v2. The search itself takes 96–105 s.

**s1 sensitivity (E4 fix, v2 → v2.1, verifier v1; analyzer date pinned).**
- Target in top 20: 51 → 52 of 100.
- CompLit standard R@20: 0.54 → 0.56. `verified` correctness differs on 1 query (p = 1).
- Conclusion: the silent semantic-channel failure barely changed s1 results. The frozen v2 numbers (E3) stand. [INFERENCE, not checked per channel: the keyword and arXiv channels already found most targets that semantic search adds.]

**LitSearch complete (agent v2, 100 queries).**
- R@5 = 0.40, R@20 = 0.58 [0.48, 0.68], R@100 = 0.68.
- Gold in the candidate pool 0.79; gold judged 0.69.
- Paired with v1 on 76 queries: R@20 0.579 → 0.618, pool recall 0.757 → 0.816. On S@20, v2 is better on 5 queries and worse on 2 (p = 0.45).
- Loss decomposition, v2 over 100 queries:
  - 21% of gold papers never retrieved;
  - 10% retrieved but below the judging cut;
  - 1% judged not relevant.
