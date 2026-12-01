# Video script (4:57)

`report/demo.mp4` is 1080p, English narration by a text-to-speech voice (`en-US-AndrewNeural`), 4:57 long.
The narration below is the exact text in `video/narrate.py`.
Every number comes from `report/report.md`.

Two sections are screen recordings of the real service, made with Playwright (`video/record_ui.py`). Nothing on them is mocked:

- **Live search** (Part 2). A new query, run in Fast mode with the full-text check on: 106 s, 82 LLM calls, 70 OpenAlex credits. It ended with "4 verified papers + 2 with one criterion open".
  Typing and the results are real time. The wait is sped up, and the caption says by how much.
- **Unanswerable request** (Part 3). CompLit unmet-0151, the Part 1 pilot query, run live the same way: 75 s, 73 LLM calls, 90 credits. It answers "No paper meets every criterion".
  The query on screen is a verbatim excerpt of the request, joined by ellipses.

The other sections are slides built from saved Part 1 sessions and the report tables (`video/render_slides.py`).

## Rebuild

Run in `report/video/`, in this order. Narration needs network access. The recordings need vLLM on :8115, embeddings on :8121, and the service on :8300 (`cd part2 && PF_TODAY=<today> .venv/bin/uvicorn paperfinder.service:app --port 8300`). A fresh search costs about 70–90 OpenAlex credits.

1. `narrate.py` writes the audio and `audio/durations.json`.
2. `render_slides.py` writes the slides to `frames/`.
3. `record_ui.py` writes `build/rec/live.webm` and `abstain.webm`, plus their event times.
4. `cut_clips.py` speeds up the waits, adds the caption bars and writes `build/clip_*.mp4`.
5. `assemble.py` writes `report/demo.mp4`.

The packages needed are `edge-tts` and `playwright` (Chrome channel), plus `ffmpeg`.

## 0:00–0:30 · The question

**On screen:** title slide, then the Asta trace for the numeric request next to Scholar Labs.

> Researchers describe the papers they need in plain language, and Ai2's Asta Find Papers is built for exactly that. I studied how it works, compared it with Google Scholar and Scholar Labs, rebuilt it on open APIs, and added one thing it lacks: checking every requirement in the full text, and saying "none" with evidence when nothing qualifies.

## 0:30–1:45 · Part 1: what Find Papers does, and where it fails

**On screen:** the trace with three criteria; the scoring code from `relevance.py`; the HARD-04 table; Asta's BLOOM summary; the unanswerable pilot with its query.

> Find Papers is a fixed workflow with LLM decisions at set points. I confirmed it three ways: Ai2's papers, the released code, and the product's own trace. It splits a request into weighted criteria, judges each paper on each criterion from its abstract, and adds up the scores. Adding them is the key detail. Take a paper that is perfect on every other criterion but clearly fails one of weight 0.3. It still scores 0.7, and 0.7 counts as "highly relevant".

> I compared five systems on the same requests. I pooled their results and judged every paper blind against its full text, with a judge validated on 220 papers whose answers are known. On a numeric request, open models above 100 billion parameters, Scholar Labs returned 14 relevant papers out of 20. Asta returned 2, and 16 of its papers violate the size requirement. Its own summary named BLOOM as the only match, but BLOOM is not in its list. On a negation request, every AI system did well, and so did a plain keyword query in Scholar.

> When no paper fits, Asta says so, but still lists the near-miss second. Labs lists it third, with no warning at all.

## 1:45–3:00 · Part 2: the agent

**On screen:** the workflow slide, then the live recording: typing the query, Search, the stage list (Understand, Retrieve, Judge, Check criteria), the verified paper with its criteria and quotes, then the LitSearch table.

> My agent, paperfinder, follows the same design, built as a LangGraph workflow. It runs on OpenAlex and arXiv, a local 27-billion-parameter model, and local embeddings, so it needs no paid keys. A fast query costs about 61 model calls and less than one cent of OpenAlex credit.

> Every paper shows which search channels found it, and every verdict comes with a quote copied from the paper.

> On 100 LitSearch questions, it puts the cited paper in the top 20 for 58 percent. Google Scholar's published Recall at 5 on this benchmark is about 20 percent against my 40, but the corpora and judges differ, so that is not a like-for-like comparison. Most misses are retrieval: 21 percent of gold papers are never found, and only 1 percent are found and then misjudged. My first version also copied Asta's weakness: on the numeric request, 18 of its top 20 papers violated the size requirement.

## 3:00–4:30 · Part 3: verify, then answer or abstain

**On screen:** the live recording of the unanswerable request, then the seed-2 table, then the limits.

> So the third part adds a verification step. It reads the open-access full text of the top 10 papers, and every verdict must quote the paper. This is the unanswerable request from Part 1, run live, with the wait sped up. It wants a paper showing that round-to-nearest converges at every batch size. The agent does not hand over the near-miss. It says no paper meets every criterion, names the closest paper and the requirement it fails, and quotes the sentence that shows it.

> I tested this on CompLit, a benchmark that mixes answerable requests with requests that have no answer. Answering the top paper every time gets 0 of 30 unanswerable cases right. With verification, it abstains correctly on 28 of 30 and still answers 14 of 32 answerable ones. This held on a second, fresh sample, and the difference is significant. A rule that answers only when the top paper is "perfectly relevant", the signal Asta shows, rarely answers at all: 2 of 32.

> I also want to be honest about the limits. Two later fixes I made were not measurably better. Claims that live only in figures cannot be checked from text. And about a third of the papers had no open full text.

## 4:30–5:00 · Close

**On screen:** the repository tree: `part1/`, `part2/`, `EVAL_LOG.md`, `report.pdf`.

> Everything is in the repository: the frozen comparison protocol, the agent, the evaluation, and a log of every change I made after looking at results. The main takeaway is that a paper finder should verify before it answers, and say clearly when nothing fits. Thank you.
