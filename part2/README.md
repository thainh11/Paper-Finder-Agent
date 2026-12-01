# paperfinder: a paper-finding agent on open scholarly APIs (Part 2) with constraint verification (Part 3)

The agent follows the semi-rigid design of Ai2 Asta Paper Finder: an LLM is used at fixed decision points
inside an engineer-written workflow. The workflow is a LangGraph `StateGraph` (nodes analyze, retrieve, judge,
expand, rank, verify, finish; conditional edges for the diligent rounds and the verify stage), and the LLM is
called through LangChain's `ChatOpenAI`. Retrieval uses only OpenAlex and arXiv, and the LLM and embedding
model sit behind OpenAI-compatible endpoints.

```mermaid
flowchart LR
  Q[query] --> A[analyze: intent, weighted criteria, metadata, queries]
  A --> R[retrieve: OpenAlex keyword x4, OpenAlex semantic x3, arXiv, title lookup]
  R --> P[pool: dedup by DOI / arXiv / OpenAlex id / title, provenance per channel]
  P --> E[pre-rank by embedding similarity]
  E --> J[judge top-N per criterion from title + abstract]
  J -->|diligent| X[expand: references, citing papers, refined queries] --> E
  J --> K[rank: level, score, tie-break by sim / year / citations]
  K -->|verify| V[Part 3: full-text check of top-V, non-compensatory gate, grounded answer or abstention]
```

## Install and run

You need Python 3.12, `pdftotext` (poppler-utils), and an OpenAlex API key (free tier: 10,000 credits a day).

```bash
cd part2
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -r requirements.txt
```

Configure the following in the environment or in `part2/.env` (KEY=VALUE lines):

| variable | default | meaning |
|---|---|---|
| `OPENALEX_API_KEY` | none | required |
| `PF_LLM_BASE_URL`, `PF_LLM_MODEL`, `PF_LLM_API_KEY` | `http://localhost:8115/v1`, `swift15-qwen38-27b`, `EMPTY` | any OpenAI-compatible chat endpoint with JSON mode |
| `PF_EMB_BASE_URL`, `PF_EMB_MODEL` | `http://localhost:8121/v1`, `Qwen3-Embedding-4B` | OpenAI-compatible embeddings endpoint |
| `PF_LLM_CONCURRENCY` | 16 | parallel LLM calls |
| `PF_CACHE_DIR` | `part2/cache` | SQLite caches of every API, LLM and embedding response; full texts |
| `PF_TODAY` | current local date | date in the analyzer prompt (part of the LLM cache key); pin it as YYYY-MM-DD to replay runs made on another day |

Run it from the command line, the HTTP service, or the browser demo:

```bash
.venv/bin/python -m paperfinder "papers that use contrastive learning to pretrain code search models" --mode fast --verify
.venv/bin/uvicorn paperfinder.service:app --port 8300   # demo page at http://localhost:8300/
curl -N "localhost:8300/api/search/stream?query=...&mode=fast&verify=true"   # SSE: step events, then result
```

Modes:
- `fast` judges 60 papers in one round, with no expansion.
- `diligent` judges 100 papers, then runs 2 expansion rounds of 80 papers each (snowballing on the 6 best seeds plus 3 refined queries).
- `--verify` turns on the Part 3 stage. It checks the top 10 papers in `fast` and the top 20 in `diligent`.

## Code map

| file | role |
|---|---|
| `paperfinder/analyzer.py` | Query analysis in one JSON LLM call. The criteria prompt is adapted from Asta's `_identify_relevance_criteria` |
| `paperfinder/sources/openalex.py`, `sources/arxiv.py` | Retrieval channels, snowballing (`cites:` filter, batch `openalex_id:` lookups), credit accounting |
| `paperfinder/models.py` | `Paper` record and the de-duplicating `Pool`, which records the channels and rank that found each paper |
| `paperfinder/judge.py` | Per-criterion judging (Perfectly / Somewhat / Not relevant plus a verbatim snippet) with Asta's weighted score and thresholds |
| `paperfinder/agent.py` | Workflow as a LangGraph `StateGraph` (per-run pool and trace passed as runtime context), modes, trace events streamed through the graph's custom stream, cost meter |
| `paperfinder/llm.py` | JSON chat calls through LangChain `ChatOpenAI`: SQLite cache keyed by the request, concurrency cap, retries, token meter |
| `paperfinder/verify.py`, `fulltext.py` | Part 3: open-access full text, verdict per criterion with quote check, gate, coverage map, near-misses, abstention |
| `paperfinder/service.py` | FastAPI service with SSE; serves the demo page and `/static/` |
| `paperfinder/static/{index.html,style.css,app.js,fonts/}` | Demo page in plain HTML/CSS/JS (no build step, no CDN); design rules in `design-system/paperfinder/MASTER.md` |
| `eval/build_gold.py` | Maps LitSearch, SPARBench and CompLit gold to OpenAlex, DOI and arXiv identifiers |
| `eval/run_bench.py`, `eval/score.py` | Resumable benchmark runs; recall@k, pool recall, cost |
| `eval/verify_runs.py`, `eval/score_answer.py` | Part 3 offline on saved runs; answer and abstention accuracy (CompLit protocol) |
| `eval/part1_runs.py` | Agent runs on the Part 1 queries, scored in the same pool with the same judge as Asta and Google Scholar |
| `eval/EVAL_LOG.md` | Dev/test splits and every change made after looking at results |

## Evaluation commands

```bash
.venv/bin/python eval/run_bench.py --bench litsearch --n 100 --mode fast
.venv/bin/python eval/run_bench.py --bench complit --filter setting=unmet --n 50 --mode fast
.venv/bin/python eval/score.py eval/runs/litsearch-fast
.venv/bin/python eval/verify_runs.py eval/runs/complit-setting_unmet-fast
.venv/bin/python eval/score_answer.py eval/runs/complit-setting_unmet-fast+verify
```

Runs stop on their own when the OpenAlex balance drops below 400 credits. Rerun the same command the next
day: finished queries are skipped and cached responses cost nothing.

## Reproduce the reported numbers offline

`eval/runs/` holds every saved run: papers, pool, trace, cost and verification. `eval/gold/` holds the mapped gold sets.
The scoring scripts need neither the network nor the models. Each command below prints a table from `eval/RESULTS.md`:

```bash
cd part2/eval
../.venv/bin/python score.py runs/litsearch-fast runs/litsearch-fast-v2 --paired            # R2, LitSearch v1 vs v2
../.venv/bin/python score.py runs/litsearch-fast-v2                                          # R2, LitSearch v2, 100 queries
../.venv/bin/python score_answer.py runs/complit-setting_{unmet,standard}-fast-s1-v2+verify  # R1, seed 1
../.venv/bin/python score_answer.py runs/complit-setting_{unmet,standard}-fast-s2-v2.1+verify{,2}  # R1b, seed 2: v1 and v2
# balanced accuracy and exact McNemar p-values for R1 (seed 1) and R1b (seed 2)
../.venv/bin/python paired_test.py "runs/complit-setting_*-fast-s1-v2+verify:verified" "runs/complit-setting_*-fast-s1-v2+verify:always" "runs/complit-setting_*-fast-s1-v2+verify:asta_rule"
../.venv/bin/python paired_test.py "runs/complit-setting_*-fast-s2-v2.1+verify2:answer" "runs/complit-setting_*-fast-s2-v2.1+verify:verified" "runs/complit-setting_*-fast-s2-v2.1+verify:always" "runs/complit-setting_*-fast-s2-v2.1+verify:asta_rule"
```

Re-running the agent itself needs the LLM and embedding endpoints and an OpenAlex key.
The vLLM model is not deterministic at temperature 0, so a rerun matches a saved run exactly only when replayed from the response cache, which is 2.1 GB and not included (available on request).
