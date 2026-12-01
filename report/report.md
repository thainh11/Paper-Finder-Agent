# Finding Papers Like Asta: Observation, an Open Agent, and Grounded Abstention

*Cazoodle trial task. Code: `part1/` (comparison pipeline, scrubbed runs in `part1/release/`), `part2/` (agent, evaluation).
The protocol, every deviation from it, and every change to the agent are logged with the code (`part1/PROTOCOL.md`, `part2/eval/EVAL_LOG.md`).*

## 1. Find Papers vs. Google Scholar

### 1.1 Method

I compare five conditions:
- `asta_fast`: Asta Find Papers, Standard search.
- `asta_diligent`: the same thread after Ai2's documented "work harder" follow-up.
- `gs_raw`: classic Google Scholar given the request verbatim.
- `gs_kw`: Google Scholar given an expert-style keyword query. An LLM wrote the query from the request alone, I froze it and audited it for answer leakage.
- `scholar_labs`: Google's AI mode.

Scholar and Labs share an index. Labs's method is unpublished, but its interface shows the same steps as Asta (decompose → retrieve → LLM-judge → explain), so the comparison can separate what the agent contributes from what the corpus contributes.

I fixed the protocol before any run, and wrote the rubrics from the request text alone and hashed them. Recall is pooled: the top 20 of every system go into one pool per query, so no system defines the denominator (AstaBench, by contrast, estimates recall from Paper Finder variants). All results are normalised to OpenAlex works. The judge sees OpenAlex metadata plus up to 15k words of open-access full text, never a system's own explanation, and it does not know which system returned the paper. It gives a verdict per criterion with a verbatim quote.

I validated the judge without human labels on 220 CompLit items with known answers, disjoint from my queries [Ko26]:

| Evidence given to the judge | Correct targets accepted | Near-misses with a false constraint caught | Random negatives rejected |
|---|---|---|---|
| Abstract only | 0.07 | – | – |
| Whole paper (frozen config) | 0.93 | 0.97 | 0.90 (3 misses on vacuous "N/A" constraints) |

Given only the abstract, the judge accepted 7% of correct targets, so abstract-level evidence cannot support a "not relevant" verdict. Part 3 builds on this result.

I planned 60 queries. Asta and Scholar have no public API, so I ran every session by hand and stopped after 2 fully run queries and 3 ungraded pilots:
- HARD-03, a negation query: 5 conditions,
- HARD-04, a numeric-threshold query: 4 conditions,
- pilots: a navigational query, a semantic query, and an unanswerable CompLit query.

With two graded queries, the results below are case studies and carry no statistical weight.

### 1.2 How Find Papers works

I checked Ai2's descriptions [Ai2-blog, Bra25 App. F.3] against the released snapshot `allenai/asta-paper-finder` and the traces the product shows:
- Analysis runs parallel LLM prompts that extract the intent (one paper or a set), metadata, ranking modifiers and weighted content criteria, the weights of required criteria sum to 1.
  A planner then routes to a title, author, metadata or broad sub-flow. The product trace shows the criteria: for HARD-04 it listed open weights, >100B parameters and documented pretraining data.
- Retrieval in fast mode combines dense snippet search (top 100), S2 relevance search (top 50) and the papers cited in those snippets, then applies a Cohere rerank and LLM judging of at most 75 papers.
  Diligent mode adds LLM reformulations (5 × 250 results), up to 3 broad-search iterations with 200 forward and 200 backward citations, and a 250-paper judging quota. It judges in growing batches (×2, decay 0.95), which AstaBench calls a "batched bandit".
- Judgement (`relevance.py`) makes one LLM call per paper with the title, abstract, snippets and citation contexts. The judge never sees the full text.
  Each criterion is labelled perfectly / somewhat / not relevant (3/1/0) with a quote of at most 20 words. The labels are summed, score = Σ w·label/3, and cut at 0.25 / 0.67 / 0.99.
  A paper that plainly fails a criterion of weight 0.3 therefore still scores 0.7, which counts as "highly relevant".
- Ranking weights the rerank score and the original order at 1 each, snippet count at 0.5, and year and citations at 0.1 each.

In practice, the follow-up switched the UI to "Running a deep search" although the Deep-search toggle was off. Lists grew from 58/65 to 106/146 papers, and stopwatch time from 65–70 s to 215–297 s.

### 1.3 Findings

A paper counts as relevant if it satisfies every criterion, or if exactly one criterion is partial or unknown and none is violated.

| | asta_fast | asta_diligent | gs_raw | gs_kw | scholar_labs |
|---|---|---|---|---|---|
| HARD-03 (fairness *not* about gender/race): relevant in top 20 | 20 | 20 | 15 | 20 | 20 |
| HARD-04 (open LLMs >100B, documented data): relevant in top 20 | 2 | 5 | 0 | – | 14 |
| HARD-04: ">100B" violated, of 20 | 16 | 10 | 11 | – | 1 |
| Stopwatch latency (s) | 65–70 | 215–297 | 0.6–2.5 | 3.8 | 6.5–8.3 |

- F1. For a well-covered topic, query formulation explains most of the "AI advantage".
  On HARD-03 every agent fills its top 20 with relevant papers, and so does the keyword query. Only Scholar given the raw sentence breaks the negation, returning 3 papers focused on gender or demographics.
- F2. Scholar Labs handles the numeric threshold much better than Asta.
  On HARD-04, Labs violates ">100B" once and Asta fast 16 times.
  Asta's judge noticed the problem and labelled 13 of those papers "Somewhat Relevant", but additive scoring kept them.
  Ai2 lists numeric ranges as a known weakness [Ai2-blog], I measure its size and show that a competitor handles it.
  My own agent copies Asta's scheme and fails the same way (18 violations, §2), which points to the additive design itself as the cause.
- F3. Asta's summary can contradict its own list.
  Asta fast wrote that "the only open-weight model … with more than 100 billion parameters and fully documented pretraining data … is BLOOM".
  Its top 20 has no BLOOM paper, only a paper about extending BLOOM, yet it does contain GLM-130B and TigerBot, which my judge verifies on all three criteria.
- F4. The systems barely overlap. Of the relevant papers found across conditions, 50/70 on HARD-03 and 13/16 on HARD-04 appear in the top 20 of only one condition.
  Asta calls its diligent result "an extensive set", but no system estimates its own recall.
- F5. Abstention is weak or absent. On the unanswerable pilot, Asta opens with "No paper perfectly matches all your criteria" and then lists 19 papers, with CompLit's near-miss at rank 2.
  Labs reports "Found 10 relevant results" with the near-miss at rank 3, and "More results" returned the same 10.
- F6. Labs cannot stand in for classic Scholar on every query. It refused the navigational pilot ("Found 0 relevant results … not designed for queries like this"). Classic Scholar ranked that paper first, and Asta returned it as its only result.
- F7. Asta under-reports its latency. It showed "Researched for 53–55 s" on runs that took 65–70 s, and reported 62 s while the page still said "Finalizing" at 98 s.

*Limitations*: two graded queries, a single run per condition, and a single judge family validated against known answers rather than human labels. The indexes differ, so some misses may be index gaps.

### 1.4 State of the art

Scholarly search moved from keyword ranking weighted by citations and title terms [Bee09] to science-specific dense retrievers [SPECTER2], LLM query expansion and LLM reranking [HyDE, RankGPT]. Two families of agents followed. Workflow agents, such as Asta and Scholar Labs (whose method is unpublished), make LLM decisions at fixed points. Trained or autonomous agents include PaSa, an RL-trained crawler and selector [He25], as well as SPAR [Shi25], PaperScout [Pan26], PaSaMaster [Du26] and Crase [Haz26].

Published reference points:
- LitSearch [Aji24]: Google Scholar Recall@5 is 0.18–0.21.
- PaSa RealScholarQuery [He25]: Google Scholar R@20 is 0.15, PaSa-7B 0.58.
- AstaBench: Paper Finder scores 39.7 at $0.063 per query, a GPT-5 ReAct agent 26.4 at $0.428.
- CompLit: the best agent abstains correctly on 53% of unanswerable requests.

Classic Scholar has the widest index but does not verify anything. Labs adds LLM decomposition, but how it verifies is not visible. Asta is the most transparent, with a visible trace and open code, but it sums criterion scores and judges from abstracts. My results above confirm three open problems: verifying hard constraints such as negation, numbers and details in the paper body [NevIR, ProSearch], knowing when a search is complete, and abstaining when nothing qualifies. Part 3 addresses the first and the third.

## 2. paperfinder: an agent on open scholarly APIs

### 2.1 Design

```mermaid
flowchart LR
  A["analyze<br/>criteria, years, queries"] --> R["retrieve<br/>OpenAlex keyword + semantic, arXiv<br/>dedup pool, provenance"]
  R --> J["judge<br/>embedding pre-rank<br/>LLM per criterion"]
  J -->|diligent| X["expand<br/>refs, citing, new queries"] --> J
  J --> K[rank] -->|verify| V["Part 3 verify<br/>full text, answer or abstain"]
```

The agent (`part2/paperfinder`, about 1,400 lines of Python plus a web UI) reproduces the semi-rigid design described in §1.2.
It is a LangGraph `StateGraph` in which the diligent loop and the verify step are conditional edges, LLM calls go through LangChain `ChatOpenAI`. Each node streams trace events over SSE to the CLI, the HTTP API and the demo page.

Design decisions:
- I use a fixed workflow instead of a ReAct agent. On AstaBench, Asta's pipeline beats a GPT-5 ReAct agent at one-seventh of the cost, and a workflow is easier to trace.
- Retrieval uses OpenAlex and arXiv, because without a Semantic Scholar key S2 search returns HTTP 429. OpenAlex provides keyword search, `search.semantic`, the citation graph, and 10k free credits per day, arXiv adds fresh preprints.
  I lose Asta's passage index over 12M full texts. Part 3 partly makes up for this by reading open-access PDFs at verification time.
- I copied Asta's criteria on purpose. The criteria and judge prompts are adapted from `asta-paper-finder`, with the same additive score and thresholds, plus a check that every judge quote appears verbatim in the paper.
  The agent is therefore an open baseline of Asta's judging, and Part 3 changes only the decision rule.
- Judging runs on a budget. In place of Asta's bandit and Cohere rerank, Qwen3-Embedding-4B pre-ranks the candidates. The judge sees the top 60 (fast), or 100 plus 2 × 80 after snowballing (diligent).
- Models are local and can be swapped. A 27B Qwen3 model runs on vLLM behind an OpenAI-compatible endpoint. A fast query costs about 61 LLM calls (34k input / 7k output tokens) and 70 OpenAlex credits (≈ $0.007).
- Every API, LLM and embedding response is cached. vLLM is not deterministic at temperature 0, so replaying the cache is the only way to reproduce a run exactly.
  The saved run files ship with the code and recompute every reported number offline. The full 2.1 GB response cache is available on request.
  I checked the move from plain asyncio to LangGraph by cache replay, and outputs were byte-identical on 49 + 2 runs. One difference on an error path (truncated JSON) surfaced later and was fixed.

### 2.2 Evaluation

Gold sets come from LitSearch [Aji24] and CompLit [Ko26], with 99% of gold papers mapped to OpenAlex, DOI or arXiv identifiers. Samples use fixed seeds and exclude Part 1 and calibration items. CompLit seed 0 is the development set, seeds 1 and 2 (s1, s2) are test sets. "CompLit standard" means its answerable queries. v1, v2 and v2.1 are agent versions: v2 and v2.1 each fix one of the two retrieval bugs described below.

| benchmark (fast) | n | R@5 | R@20 [95% CI] | gold in candidate pool |
|---|---|---|---|---|
| LitSearch, v1 → v2 (paired) | 76 | 0.42 → 0.41 | 0.58 → 0.62 | 0.76 → 0.82 |
| LitSearch, v2 | 100 | 0.40 | 0.58 [0.48, 0.68] | 0.79 |
| CompLit standard: v1 dev → v2 test s1 → v2.1 test s2 (three different samples) | 50 each | 0.30 → 0.50 → 0.56 | 0.32 → 0.54 → 0.64 | 0.42 → 0.82 → 0.88 |

Only the first LitSearch row compares versions on the same queries. The CompLit row changes the version and the sample at each step, so it does not measure a version gain.

Most gold papers are lost at retrieval. On LitSearch, 21% of gold papers are never retrieved and 10% are retrieved but fall below the judging cut, only 1% are judged not relevant.

I found both retrieval bugs by error analysis, tracking where gold papers are lost and which channel calls fail:
- Found on dev and fixed in v2: descriptive CompLit requests were routed to a title-only "specific paper" path. v2 runs every channel for them.
- Found on test and fixed in v2.1: OpenAlex's semantic endpoint rejects date filters with HTTP 400, which silently disabled semantic search on 24/50 queries. Rerunning s1 with the fix changed the result of one query.

On the same pool and with the same judge as Part 1 (descriptive only), I score each system by the harmonic mean of pooled recall@20 and nDCG@10. My agent scores 1.00 on HARD-03 in both fast and diligent mode, against 0.91–0.95 for Asta and 0.98 for Labs. On HARD-04 it scores 0.20, about the same as Asta fast (0.18) and far below Labs (0.80), with 18/20 papers violating ">100B". Latency is 40–104 s.

For context only, since corpora and judges differ: Recall@5 on LitSearch is 0.40 here and 0.18–0.21 for Google Scholar [Aji24]. On CompLit standard, my top-1 accuracy is 0.36, PaSa scores 0.43 and BM25 0.29 [Ko26].

*Limitations*: a single LLM, whose fine-tune is shared with another project, partial benchmark gold, samples of 50–100 queries because of OpenAlex credit limits, and latencies that include cache hits.

## 3. Constraint verification and grounded abstention

### 3.1 The need

Users often need papers that meet *every* requirement: a method on a given dataset, a model above a size, a result in a given direction. When no such paper exists, the useful answer is "none, here is the closest paper and why it fails". Part 1 shows that current systems rarely give it:
- additive scoring keeps papers that fail one requirement (F2: 16/20 violations for Asta, 18/20 for my baseline),
- abstracts cannot refute requirements (§1.1: 7% vs 93%),
- near-misses are presented as answers (F5).

On CompLit, the best agent abstains on 53% of unanswerable queries, Claude Code on 26%, and all others on fewer than 20%. The authors conclude that verifying every constraint "must be trained explicitly" [Ko26].

### 3.2 What I built

I added a training-free stage after ranking (`verify.py`, on by default):
1. It reads the full text of the top 10 papers: the arXiv PDF, else OpenAlex's open-access location, up to 12k words. If neither exists, it falls back to the abstract and says so.
2. It extracts a checklist of 1–8 atomic requirements from the request. The checklist is kept separate from the retrieval criteria so that explicit values and claimed results are never merged away.
3. It gives a verdict per requirement (satisfied / partial / not satisfied / unknown) with a verbatim quote. A quote that cannot be found in the paper downgrades the verdict to unknown.
   A second pass re-reads each "satisfied" quote on its own and refutes the requirement if the quote states the opposite.
4. It combines verdicts without compensation, so one refuted requirement rejects the paper. The agent answers with the papers that have no refutation and at most one open requirement.
   If no paper qualifies, it abstains and shows why: a coverage map of how many checked papers satisfy each requirement, and the near-misses, each with the quote that refutes it.

On the unanswerable pilot of F5, where Asta ranked the near-miss 2nd and Labs 3rd, my agent abstains. It names that paper and the failed requirement ("round-to-nearest converges … across batch sizes"), and quotes the paper: "SR can maintain training stability and performance where round-to-nearest (RTN) fails" (demo, Figure 1).

![Figure 1. The demo UI abstaining on the unanswerable pilot (CompLit unmet-0151): coverage map with the never-satisfied requirement, and the near-miss with the quote that refutes it.](fig_abstain.webp){width=80%}

Asta also judges sub-criteria, but it sums them and works from abstracts. WisPaper verifies criteria one by one but is not evaluated on abstention [Ju25]. What I add is evidence that a training-free full-text stage produces grounded abstention, measured with CompLit's own answer-or-abstain protocol.

### 3.3 Evidence

Each decision policy returns one paper or abstains. All policies share one retrieved pool and one set of baseline judgements, so only the decision rule differs. I score the queries whose target reaches the baseline top 20: the gold paper on answerable queries, CompLit's near-miss on unanswerable ones. On the remaining queries, abstaining is not penalised. The first verifier (v1, without step 2 and without the quote re-check in step 3) was frozen on dev and tested on s1. Error analysis on s1 led to those two additions (v2), which I froze on dev and tested once on a fresh s2.

| decision policy | s1 answerable: correct answer | s1 unanswerable: correct abstention | s1 balanced acc. (all 100) | s2 answerable | s2 unanswerable | s2 balanced acc. (all 100) |
|---|---|---|---|---|---|---|
| always answer the top paper | 18/27 | 0/24 | 0.38 | 19/32 | 0/30 | 0.28 [0.19, 0.36] |
| answer only if "perfectly relevant" (Asta's signal) | 1/27 | 23/24 | 0.50 | 2/32 | 30/30 | 0.52 [0.50, 0.55] |
| verification, v1 | 11/27 | 19/24 | **0.56** | 13/32 | 27/30 | 0.60 [0.53, 0.67] |
| verification, v2 (checklist + quote re-check) | – | – | – | 14/32 | 28/30 | **0.62 [0.55, 0.69]** |

- Verification raises correct abstentions from 0 to 19/24 on s1 and to 27–28/30 on s2, at a cost of 5–7 answerable queries. Exact McNemar against always answering gives p = 0.005 on s1 and p < 0.001 on s2, so the effect held on fresh data.
- It beats Asta's "perfectly relevant" signal (s2 v2: p = 0.013). That signal abstains well only because it almost never answers (1–2 correct answers).
- The two fixes are not measurably better (v2 vs v1: 8 vs 6 discordant queries, p = 0.79). I keep v2 for its rationale but claim no gain from it.
- Verification costs at most 10 (v1) or 21 (v2) extra LLM calls with inputs of up to 12k words, and adds a median 54–74 s to a search of about 100 s.

Failure analysis on s1:
- Of 5 near-misses wrongly verified, the analyzer had dropped the injected constraint in 3. In the other 2, the verifier's own quote contradicted its verdict, e.g. "well with ν = 0.01, but not with ν = 0.001". These two failure types led to the fixes.
- Of 27 answerable targets, 12 stayed undecided: 8 had one or two requirements the text leaves unknown, and 4 had one partial. 3 were refuted on over-specified criteria.
- Text cannot check claims made in figures or tables, and CompLit builds most unanswerable queries by reversing a figure claim (42/50 on s1).
- About a third of checked papers had no open full text.

The UI keeps papers with one open criterion and uncertain papers visible below the answer, so the user still sees them when the agent abstains.

## 4. Use of AI tools

I used Claude (Anthropic) through a coding-agent harness throughout the project: to verify the sources of the literature survey, to draft the protocol, rubrics and keyword queries, to write the pipelines, the agent and the UI, and to run analyses and draft this report. Two Claude sub-agents judged the calibration set blind. A Claude model (default tier) is also the frozen relevance judge in Part 1, §1.1 describes its validation. The Part 2 agent runs on local open models, a Qwen3-27B LLM and Qwen3-Embedding-4B.

The following decisions were mine. I ran every product session (Asta, Scholar, Labs) by hand and narrowed the scope by stopping manual runs after two queries, using no paid keys, and comparing with Asta through published numbers. I also chose the Part 3 topic and moved the agent to LangGraph.

My checks caught these errors in AI output:
- LLM-drafted rubrics and keyword queries leaked answer titles. A leakage audit and 15 logged overrides fixed them.
- A sub-agent wrote an unsupported note into a data report, which I removed.
- Several draft claims were weakened or corrected after I checked them against the data.
- Every bug reported in §2.2 was in AI-written code and was found by counting lost gold papers and failed channel calls.

## References

- [Ai2-blog] Ai2. *Introducing Ai2 Paper Finder*, 2025. https://allenai.org/blog/paper-finder, code: github.com/allenai/asta-paper-finder.
- [Aji24] Ajith et al. *LitSearch*. EMNLP 2024. arXiv:2407.18940.
- [Bee09] Beel & Gipp. *Google Scholar's Ranking Algorithm: An Introductory Overview*. ISSI 2009.
- [Bra25] Bragg et al. *AstaBench*. ICLR 2026. arXiv:2510.21652.
- [He25] He et al. *PaSa*. ACL 2025. arXiv:2501.10120.
- [Ju25] Ju et al. *WisPaper*. arXiv:2512.06879.
- [Ko26] Ko et al. *CompLit*. arXiv:2610.28658.
- [SPECTER2] Singh et al. *SciRepEval*. arXiv:2211.13308.
- [HyDE] Gao et al. arXiv:2212.10496.
- [RankGPT] Sun et al. arXiv:2304.09542.
- [NevIR] Weller et al. arXiv:2305.07614.
- [ProSearch] *ProSearch*. arXiv:2610.41396.
- [Shi25] Shi et al. *SPAR*. arXiv:2507.15245.
- [Pan26] Pan et al. *PaperScout*. Findings of EMNLP 2026. arXiv:2601.10029.
- [Du26] Du et al. *PaSaMaster: Towards Recursive Self-Evolving Agentic Literature Retrieval*. arXiv:2605.14306.
- [Haz26] Hazra et al. *Crase: Structurally-bounded Agentic Graph Exploration*. arXiv:2608.24809.
- Google. *Scholar Labs*, 2025-11-18. blog.google/products-and-platforms/products/education/google-scholar-labs.
- Priem et al. *OpenAlex*. arXiv:2205.01833.
