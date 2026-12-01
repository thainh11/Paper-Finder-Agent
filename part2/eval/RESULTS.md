# Part 2/3 results (report-ready numbers)

Status 2026-11-30. Provenance and every decision behind these numbers are in `EVAL_LOG.md` (E1 to E7).
All scheduled runs are complete.

## R1. Part 3 on the CompLit test set, seed 1 (agent v2, verifier v1, fast, top-V = 10, n = 50 + 50)

All policies use the same retrieved pool and the same baseline judgements. "Target in top 20" restricts to queries where the
gold paper (standard) or CompLit's near-miss (unmet) is in the baseline top 20. Those are the queries where the choice between
answering and abstaining is actually tested.

| policy | answerable: correct answer (target in top 20) | unanswerable: correct abstention (target in top 20) | balanced accuracy, all 100 [95% CI] |
|---|---|---|---|
| always answer top-1 | 18/27 | 0/24 | 0.38 [0.29, 0.47] |
| "perfectly relevant" rule (Asta's signal, our judge) | 1/27 | 23/24 | 0.50 [0.47, 0.53] |
| **verified (Part 3)** | **11/27** | **19/24** | **0.56 [0.49, 0.63]** |
| not_refuted (Part 3, lenient) | 19/27 | 8/24 | 0.47 [0.37, 0.57] |

- **Paired exact McNemar tests, all 100 queries:**
  - `verified` vs `always`: p = 0.005 (28 vs 10 discordant).
  - `verified` vs the "perfectly relevant" rule: p = 0.18.
  - `verified` vs `not_refuted`: p = 0.12.
- **The trade-off is the result.** A gate on the "perfectly relevant" label abstains almost everywhere. Always answering never
  abstains. Verification is the only policy that does both at useful rates.
- **Dev → test:**
  - Unmet, conditional: 17/22 on dev, 19/24 on test.
  - Standard, conditional: 6/16 on dev, 11/27 on test.
- When Part 3 abstains, it names the near-miss and the criterion that fails in 8/50 unmet queries, each backed by a verbatim quote.
- **Extra latency** (median): +26 s on unmet and +61 s on standard, on top of a 103 s search; at most 10 additional LLM calls.

**Why it still fails (test set):**

| failure | count | cause |
|---|---|---|
| near-miss wrongly verified | 5/24 | 3: the analyzer dropped the injected constraint; 2: the verifier's own quote states the opposite of its verdict (quote exists ≠ quote supports the verdict) |
| gold refuted | 3/27 | the criterion is stricter than the paper (numeric or design detail) |
| gold left `uncertain` | 12/27 | 8 have an `unknown` criterion (detail absent from text or figures), 4 have a `partial` one |
| verified paper is not the gold | 5 | 2: gold not retrieved; 3: another paper also verified (our criteria are looser than CompLit's list) |

Full text was available for 74% of checked papers on standard and 57% on unmet; the rest were checked on the abstract alone.

## R1b. Replication on fresh seed 2 and the verifier v2 improvements (EVAL_LOG E5, E7)

Agent v2.1; verifier v1 and verifier v2 run on the same retrieved pool. Target in top 20: 32/50 standard, 30/50 unmet.

| policy | answerable: correct answer (target in top 20) | unanswerable: correct abstention (target in top 20) | balanced accuracy, all 100 [95% CI] |
|---|---|---|---|
| always answer top-1 | 19/32 | 0/30 | 0.28 [0.19, 0.36] |
| "perfectly relevant" rule | 2/32 | 30/30 | 0.52 [0.50, 0.55] |
| verifier v1 `verified` | 13/32 | 27/30 | 0.60 [0.53, 0.67] |
| **verifier v2, agent's answer** | **14/32** | **28/30** | **0.62 [0.55, 0.69]** |

- Both verifiers vs always: p < 0.001. v2 vs the "perfectly relevant" rule: p = 0.013 (12 vs 2 discordant).
- **v2 vs v1: p = 0.79 (8 vs 6 discordant).** The two improvements are not detectable at n = 100.
- s1 sensitivity to the E4 fix: the target reached the top 20 in 52 queries instead of 51; `verified` changed on 1 query. The R1 numbers stand.

## R2. Retrieval (Part 2 agent, fast)

| benchmark | version | n | R@5 | R@20 [95% CI] | gold in candidate pool | median LLM calls / OpenAlex credits |
|---|---|---|---|---|---|---|
| LitSearch (s0) | v1 | 76 | 0.42 | 0.58 [0.47, 0.69] | 0.76 | 61 / 70 |
| LitSearch (s0), paired | v1 → v2 | 76 | 0.42 → 0.41 | 0.58 → 0.62 | 0.76 → 0.82 | 61 / 70 |
| LitSearch (s0) | v2 | 100 | 0.40 | 0.58 [0.48, 0.68] | 0.79 | 61 / 70 |
| CompLit standard, dev s0 | v1 | 50 | 0.30 | 0.32 [0.20, 0.46] | 0.42 | 21 / 30 |
| CompLit standard, test s1 | v2 | 50 | 0.50 | 0.54 [0.40, 0.68] | 0.82 | 61 / 75 |
| CompLit standard, test s1 | v2.1 (E4 fix) | 50 | 0.50 | 0.56 [0.42, 0.70] | 0.84 | 61 / 90 |
| CompLit standard, fresh s2 | v2.1 | 50 | 0.56 | 0.64 [0.50, 0.76] | 0.88 | 61 / 90 |

- On LitSearch (76 paired queries, S@20), v2 is better on 5 and worse on 2 (p = 0.45).
- The v1 → v2 change (E1) only affects queries the analyzer labels `specific`.
- Where LitSearch v2 loses gold papers: 21% never retrieved, 10% retrieved but never judged, 1% judged not relevant.

## R3. Head-to-head on the Part 1 queries (same pool, same frozen D8 judge, top 20)

| query | measure | asta_fast | asta_diligent | gs_raw | gs_kw | scholar_labs | pf_fast | pf_diligent |
|---|---|---|---|---|---|---|---|---|
| HARD-03 (negation) | score | 0.91 | 0.95 | 0.82 | 1.00 | 0.98 | 1.00 | 1.00 |
| | relevant / 20 | 20 | 20 | 15 | 20 | 20 | 20 | 20 |
| HARD-04 (>100B, numeric) | score | 0.18 | 0.39 | 0.00 | – | 0.80 | 0.20 | 0.20 |
| | ">100B" violated / 20 | 16 | 10 | 11 | – | 1 | 18 | 17 |
| latency (s) | | 65–70 | 215–297 | 0.6–2.5 | 3.8 | 6.5–8.3 | 40–42 | 54–104 |

- There are 2 queries, so this is descriptive only (PROTOCOL D13/D14).
- Our agent copies Asta's additive criteria scoring and fails HARD-04 the same way. That failure is the motivation for Part 3.

## R4. Published numbers for context (direction B: different corpora, judges and samples; NOT a controlled comparison)

| benchmark | system | number | source |
|---|---|---|---|
| CompLit unmet (correct abstention) | Codex CLI (GPT-5.6) / Claude Code (Opus 4.8) / Kimi-K3 / PaSa | 52.7% / 26.3% / 18.7% / 8.7% | CompLit Table 2 |
| CompLit standard (accuracy) | Codex / Claude Code / Qwen3-Embed-8B + rerank / PaSa / BM25 | 87.1% / 86.0% / 66.0% / 42.6% / 28.9% | CompLit Table 2 |
| *ours, CompLit (all 50, `verified`)* | *paperfinder v2 + Part 3, local 27B LLM, OpenAlex* | *unmet 90%, standard 22% (`always`: 36%)* | *R1* |
| LitSearch | Google Scholar, Recall@5 | 20.5% (inline) / 17.5% (author-written), 80 queries | LitSearch Table 7 |
| LitSearch | Asta Paper Finder: queries with ≥ 1 "perfectly relevant" paper | 89% (fast 85%) | Ai2 blog |
| *ours, LitSearch* | *paperfinder v2, Recall@5 / R@20* | *0.39 / 0.65 (49 queries)* | *R2* |
| PaperFindingBench | Asta Paper Finder / ReAct GPT-5 | 39.7 / 26.4 | AstaBench Table 5 |

- Unmet abstention rates are not comparable as-is. CompLit's agents search the open web for minutes; ours abstains more easily when
  retrieval finds nothing close, hence the conditional column in R1.
- Asta's 89% is self-judged by Asta. Our agent's own "perfectly relevant" rate on LitSearch v2 is 0.90, but it is also self-judged and not evidence.
