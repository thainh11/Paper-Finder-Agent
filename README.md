# Finding Papers Like Asta: Observation, an Open Agent, and Grounded Abstention

My submission for the Cazoodle paper-finder trial task. It has three parts:

1. Part 1 compares Ai2 Asta Find Papers with classic Google Scholar and Scholar Labs, and documents how Find Papers works.
2. Part 2 is `paperfinder`, an agent built on the same design as Find Papers. It searches OpenAlex and arXiv and runs on local open models.
3. Part 3 adds a full-text verification stage. The agent answers only with papers that meet every requirement of the request. When none does, it abstains and shows which requirement each near-miss fails, with a quote from the paper.

The report is [`report/report.pdf`](report/report.pdf) (6 pages including references). Its source is `report/report.md`. Detailed agent documentation is in [`part2/README.md`](part2/README.md).

## Main results

| Part | Result | Report |
|---|---|---|
| 1 | On a request for open LLMs above 100B parameters, 16 papers in Asta fast's top 20 violate the size limit, against 1 for Scholar Labs. Only two queries were graded, so these results are case studies. | §1.3 |
| 2 | LitSearch, 100 queries: Recall@5 0.40, Recall@20 0.58 [0.48, 0.68]. The published Recall@5 for Google Scholar is 0.18–0.21, on a different corpus and with a different judge. | §2.2 |
| 3 | CompLit, fresh test sample of 100 queries: balanced accuracy 0.62 [0.55, 0.69], against 0.28 for always answering with the top paper (exact McNemar p < 0.001). The agent abstains correctly on 28 of 30 unanswerable queries. | §3.3 |

![The demo UI abstaining on an unanswerable CompLit query: a coverage map with the requirement no paper satisfies, and the near-miss with the quote that refutes it.](report/fig_abstain.webp)

## Repository layout

```
README.md
report/
  report.pdf, report.md      the report and its source
  build_pdf.sh, style.css    rebuild the PDF
  fig_abstain.webp           Figure 1 of the report
  video/, video_script.md    scripts that build the demo video, and its narration
part1/                       Part 1: Find Papers vs. Google Scholar
  PROTOCOL.md                frozen protocol and log of every deviation from it (in Vietnamese)
  RUNLIST.md                 instructions for the manual product sessions (in Vietnamese)
  data/                      query set, frozen rubrics with their sha256 lock, judge calibration sets,
                             normalised results, grades
  data/sources/              LitSearch, SPARBench and CompLit files the query set was built from
  prompts/                   rubric and judge prompts
  release/runs/              de-identified product runs: run records, saved pages, parsed results
  judging/                   blind judge inputs and outputs, for the calibration sets and the pooled results
  analysis/                  per-query scores and the summary tables
  scripts/                   the pipeline: build queries, normalise, pool, fetch evidence, judge, analyse
part2/                       Parts 2 and 3
  README.md                  agent documentation: configuration, modes, code map, benchmark commands
  paperfinder/               the agent, the verification stage, the FastAPI service and the demo UI
  eval/                      gold sets, fixed samples, saved runs, scoring scripts, run logs
    EVAL_LOG.md              dev/test splits and every change made after looking at results
    RESULTS.md               every reported number, with the runs it comes from
  design-system/             design rules for the demo UI
```

## Requirements

- Python 3.12. Each part has its own `requirements.txt` with pinned versions.
- `pdftotext` (poppler-utils) to extract full texts. Only `part1/scripts/fetch_evidence.py` and the Part 3 verification stage use it.
- Reproducing the reported numbers needs no network access, no API key and no model.
- Running the agent needs an OpenAI-compatible chat endpoint with JSON mode, an OpenAI-compatible embeddings endpoint, and an OpenAlex API key. The free OpenAlex tier gives 10,000 credits a day.

Set up both environments from the repository root. The Part 1 scripts read `part1/runs/`, so first copy the de-identified runs there:

```bash
cp -r part1/release/runs part1/runs
(cd part1 && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt)
(cd part2 && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt)
```

## Reproduce the reported numbers offline

Every command below reads only files shipped in this repository.

### Part 1

```bash
cd part1
# re-parse the saved product pages and compare them with the run records in runs/
.venv/bin/python scripts/parse_html.py check
# per-query scores and summary tables from the saved grades, written to analysis/
.venv/bin/python scripts/analyze.py
# judge calibration with whole-paper evidence (the frozen judge configuration)
.venv/bin/python scripts/score_calibration.py --key judging/calibration2/key.json --dir calibration2 \
  --items blind_items_whole.jsonl --cal judge_calibration2.jsonl \
  A_whole=judging/calibration2/judgeA_whole.jsonl B_whole=judging/calibration2/judgeB_whole.jsonl
# first calibration run, including the abstract-only condition
.venv/bin/python scripts/score_calibration.py --key judging/calibration/key.json --dir calibration \
  A_full=judging/calibration/judgeA_full.jsonl A_abstract=judging/calibration/judgeA_abstract.jsonl \
  B_full=judging/calibration/judgeB_full.jsonl
```

| Output | Report |
|---|---|
| `analysis/summary.md` (rows HARD/negation and HARD/numeric) and `analysis/per_query.csv` | §1.3 table, and the Part 1 scores of my agent in §2.2 (columns `pf_fast`, `pf_diligent`) |
| `judging/calibration2/report.json`, judge `A_whole` | §1.1, whole-paper row: 0.933, 0.967, 0.90 |
| `judging/calibration/report.json`, judge `A_abstract` | §1.1, abstract-only row: 0.067 |

The protocol planned 60 queries, so most rows of the summary are empty. Only HARD-03 and HARD-04 were graded. Judge `B` in both calibration files is a smaller model that I used only as a sensitivity check.

### Parts 2 and 3

Run names encode the benchmark, the CompLit setting (`standard` = answerable, `unmet` = unanswerable), the sample seed (`s0` is the development sample, `s1` and `s2` are test samples) and the agent version (`v1` when there is no suffix, then `v2` and `v2.1`). A `+verify` suffix marks verifier v1, and `+verify2` marks verifier v2. Section 2.2 of the report explains what changed between versions.

```bash
cd part2/eval
P=../.venv/bin/python
$P score.py runs/litsearch-fast runs/litsearch-fast-v2 --paired
$P score.py runs/litsearch-fast-v2
$P score.py runs/complit-setting_standard-fast runs/complit-setting_standard-fast-s1-v2 \
  runs/complit-setting_standard-fast-s2-v2.1
$P paired_test.py "runs/complit-setting_*-fast-s1-v2+verify:verified" \
  "runs/complit-setting_*-fast-s1-v2+verify:always" "runs/complit-setting_*-fast-s1-v2+verify:asta_rule"
$P paired_test.py "runs/complit-setting_*-fast-s2-v2.1+verify2:answer" \
  "runs/complit-setting_*-fast-s2-v2.1+verify:verified" "runs/complit-setting_*-fast-s2-v2.1+verify:always" \
  "runs/complit-setting_*-fast-s2-v2.1+verify:asta_rule"
$P score_answer.py runs/complit-setting_{unmet,standard}-fast-s2-v2.1+verify{,2}
```

| Command | Report |
|---|---|
| `score.py` on the two LitSearch runs, paired | §2.2 table, LitSearch v1 → v2 on the same 76 queries |
| `score.py` on `litsearch-fast-v2` | §2.2 table, LitSearch v2 on 100 queries |
| `score.py` on the three CompLit standard runs | §2.2 table, CompLit row (dev with v1, s1 with v2, s2 with v2.1) |
| first `paired_test.py` | §3.3 table, s1 columns, and p = 0.005 against always answering |
| second `paired_test.py` | §3.3 table, s2 columns, and the p-values 0.79, < 0.001 and 0.013 |
| `score_answer.py` | per-setting accuracy, abstention rate and latency for s2 |

The policies are `always` (answer with the top paper), `asta_rule` (answer only with a paper judged "perfectly relevant", the signal Asta shows), `verified` (verifier v1) and `answer` (verifier v2). The bootstrap intervals use one fixed seed shared by all runs given to `paired_test.py`, so an interval can move by 0.01 if you change the order of the arguments.

## Run the agent

Put the settings in `part2/.env` as `KEY=VALUE` lines, or export them:

```bash
cd part2
export OPENALEX_API_KEY=...
export PF_LLM_BASE_URL=http://localhost:8115/v1 PF_LLM_MODEL=<chat model> PF_LLM_API_KEY=EMPTY
export PF_EMB_BASE_URL=http://localhost:8121/v1 PF_EMB_MODEL=Qwen3-Embedding-4B

.venv/bin/python -m paperfinder "papers that use contrastive learning to pretrain code search models" --mode fast --verify
.venv/bin/uvicorn paperfinder.service:app --port 8300   # demo UI at http://localhost:8300/
```

- `--mode fast` judges 60 candidates in one round. `--mode diligent` adds two rounds of citation snowballing and refined queries.
- `--verify` turns on the Part 3 stage, which reads the full text of the top 10 papers (top 20 in diligent mode).
- A fast search costs about 61 LLM calls and 70 OpenAlex credits. Verification adds up to 21 LLM calls.
- The local LLM is not deterministic at temperature 0, so a fresh run can differ slightly from the saved runs.

`part2/README.md` lists every setting, the HTTP streaming API and the commands that rerun the benchmarks.

Rerunning Part 1 from scratch takes more than the agent does: the product sessions are manual (`part1/RUNLIST.md`), normalisation and evidence fetching need an OpenAlex key, and the judge needs an LLM backend passed to `scripts/judge_lib.py`. Section 14 of `part1/PROTOCOL.md` lists the steps. `scripts/selftest.py` runs the whole pipeline on synthetic runs, and it calls OpenAlex, Crossref and arXiv (a few hundred OpenAlex credits).

## Rebuild the report

`report/build_pdf.sh` converts `report/report.md` to PDF with pandoc and headless Chrome or Chromium. On the first run it downloads `mermaid.min.js` into `report/vendor/`.

## What is not included, and why

- Raw product pages are included only in de-identified form (`part1/release/runs/`). E-mail addresses, the account holder's name, IP addresses and session ids are removed or pseudonymised.
- Open-access PDFs and extracted full texts are not included, because they are third-party copyrighted documents. The judge inputs in `part1/judging/` keep the passages the judge saw, so its verdicts can still be audited.
- The caches are not included. `part2/cache/` holds every OpenAlex, LLM and embedding response (2.1 GB) and is available on request. `part1/cache/` and `part2/eval/cache/` hold the lookups made while normalising results and mapping gold papers. The saved runs and results reproduce every number without them, but replaying `part2/cache/` is the only way to rerun the agent exactly.
- The benchmark files in `part1/data/sources/` are public datasets, redistributed only so that the gold mapping can be reproduced. Their licences are those of the original releases.

## Use of AI tools

I used Claude (Anthropic) through a coding-agent harness to verify literature sources, draft the protocol and rubrics, write the code, run analyses and draft the report. A Claude model is also the frozen relevance judge in Part 1. The Part 2 agent runs on local open models. Section 4 of the report describes which decisions were mine and which errors in AI output my checks caught.

## Acknowledgements

- The analyzer and judge prompts in `part2/paperfinder/` are adapted from [allenai/asta-paper-finder](https://github.com/allenai/asta-paper-finder) (Apache-2.0).
- Benchmarks: [LitSearch](https://github.com/princeton-nlp/LitSearch) (MIT), [SPARBench](https://github.com/xiaofengShi/SPAR) (MIT) and [CompLit](https://huggingface.co/datasets/dayoon/CompLit) (CC BY 4.0).
- Scholarly metadata and search come from [OpenAlex](https://openalex.org) and the [arXiv API](https://info.arxiv.org/help/api/).
