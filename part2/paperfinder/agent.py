"""Paper-finding agent: a fixed workflow with LLM decisions at a few points, like Asta Paper Finder,
orchestrated as a LangGraph StateGraph.

analyze -> retrieve (OpenAlex keyword + OpenAlex semantic + arXiv, or title lookup for a known paper)
-> embedding pre-rank -> per-criterion LLM judge -> [diligent: expand (snowball + query refinement) -> judge]
-> rank -> [verify] -> finish. Every step emits a trace event through the graph's custom stream; every paper
keeps the channels that found it."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, TypedDict

import numpy as np
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from .analyzer import Analysis, analyze
from .embed import embed
from .judge import judge_all
from .llm import chat_json
from .meter import METER, Meter
from .models import Paper, Pool
from .verify import verify_result
from .sources import arxiv, openalex as oa

Emit = Callable[[dict], Awaitable[None] | None]


@dataclass
class ModeConfig:
    judge_initial: int  # papers sent to the LLM judge after the first retrieval
    rounds: int  # expansion rounds (snowball + refined queries)
    seeds: int  # highly relevant papers used as snowball seeds per round
    judge_per_round: int
    citing_per_seed: int = 50


MODES = {
    "fast": ModeConfig(judge_initial=60, rounds=0, seeds=0, judge_per_round=0),
    "diligent": ModeConfig(judge_initial=100, rounds=2, seeds=6, judge_per_round=80),
}


@dataclass
class Result:
    query: str
    mode: str
    analysis: dict
    papers: list[dict]
    trace: list[dict] = field(default_factory=list)
    cost: dict = field(default_factory=dict)
    latency_s: float = 0.0
    pool: list[dict] | None = None  # every candidate (compact), only when keep_pool=True
    answer: dict | None = None  # Part 3 grounded answer / abstention, only when verify=True


class Run:
    """Per-request working memory shared by the graph nodes: the candidate pool, the trace and the query vector."""

    def __init__(self, query: str, mode: str):
        self.query, self.mode, self.cfg = query, mode, MODES[mode]
        self.trace: list[dict] = []
        self.pool = Pool()
        self.t0 = time.monotonic()
        self.qvec: np.ndarray | None = None
        self.used_seeds: set[str] = set()

    def emit(self, step: str, **data) -> None:
        ev = {"t": round(time.monotonic() - self.t0, 2), "step": step, **data}
        self.trace.append(ev)
        get_stream_writer()(ev)

    async def gather_channels(self, jobs: list[tuple[str, Awaitable[list[Paper]]]]) -> int:
        results = await asyncio.gather(*(j for _, j in jobs), return_exceptions=True)
        new = 0
        for (channel, _), res in zip(jobs, results):
            if isinstance(res, Exception):
                self.emit("channel_error", channel=channel, error=f"{type(res).__name__}: {res}"[:300])
                continue
            for rank, p in enumerate(res, 1):
                new += self.pool.add(p, channel, rank)[1]
        return new

    async def prerank(self, an: Analysis, papers: list[Paper]) -> None:
        todo = [p for p in papers if p.sim is None]
        if self.qvec is None:
            self.qvec = (await embed([an.query], is_query=True))[0]
        if todo:
            mat = await embed([f"{p.title}\n{p.abstract}" for p in todo])
            for p, s in zip(todo, mat @ self.qvec):
                p.sim = round(float(s), 4)

    def in_scope(self, an: Analysis, p: Paper) -> bool:
        if an.year_min and p.year and p.year < an.year_min:
            return False
        return not (an.year_max and p.year and p.year > an.year_max)

    def unjudged(self, an: Analysis) -> list[Paper]:
        c = [p for p in self.pool if p.judgement is None and self.in_scope(an, p)]
        return sorted(c, key=lambda p: -(p.sim or 0))

    # ------------------------------------------------------------------ steps
    async def initial_retrieval(self, an: Analysis) -> None:
        yr = an.years
        jobs: list[tuple[str, Awaitable[list[Paper]]]] = []
        if an.intent == "specific":
            # A described-but-unnamed paper (CompLit-style) needs the full set retrieval too: on 50 CompLit
            # dev queries the title lookup + raw-query channels alone left the target out of the pool in 29/44.
            if an.title_guess:
                jobs.append(("title", oa.title_search(an.title_guess, 10)))
            jobs.append(("sem:q", oa.semantic_search(an.query, 50, **yr)))
        jobs += [(f"kw:{i}", oa.keyword_search(q, 50, **yr)) for i, q in enumerate(an.keyword_queries)]
        jobs += [(f"sem:{i}", oa.semantic_search(q, 50, **yr)) for i, q in enumerate(an.semantic_queries)]
        jobs.append(("arxiv", arxiv.search(an.keyword_queries[0], 30)))
        new = await self.gather_channels(jobs)
        self.emit("retrieve", channels=[c for c, _ in jobs], new_papers=new, pool=len(self.pool))

    async def judge_batch(self, an: Analysis, n: int, label: str) -> list[Paper]:
        await self.prerank(an, list(self.pool))
        batch = self.unjudged(an)[:n]
        await judge_all(an, batch)
        lv = [p.level for p in batch]
        self.emit("judge", round=label, judged=len(batch), perfect=lv.count(3), high=lv.count(2),
                  somewhat=lv.count(1))
        return batch

    async def refine_queries(self, an: Analysis, good: list[Paper]) -> list[str]:
        titles = "\n".join(f"- {p.title}" for p in good[:8])
        raw = await chat_json(
            "You help a literature search. Given the request and papers already found to be relevant, write 3 new "
            "short keyword queries (3-6 words) that would find OTHER relevant papers using different terminology "
            'than the queries already used. Output JSON {"queries": [...]}.',
            f"Request: {an.query}\nQueries used: {an.keyword_queries}\nRelevant papers found:\n{titles}",
            max_tokens=300)
        used = {q.lower() for q in an.keyword_queries}
        return [q for q in (raw.get("queries") or []) if isinstance(q, str) and q.lower() not in used][:3]

    async def expand(self, an: Analysis, rnd: int) -> int:
        good = sorted((p for p in self.pool if (p.level or 0) >= 2), key=lambda p: -(p.score or 0))
        seeds = [p for p in good if p.openalex and p.key not in self.used_seeds][: self.cfg.seeds]
        self.used_seeds.update(p.key for p in seeds)
        jobs: list[tuple[str, Awaitable[list[Paper]]]] = []
        refs = list(dict.fromkeys(r for s in seeds for r in s.refs))
        if refs:
            jobs.append((f"refs:{rnd}", oa.works_by_ids(refs[:400])))
        jobs += [(f"cites:{rnd}:{s.key}", oa.citing(s.openalex, self.cfg.citing_per_seed, **an.years)) for s in seeds]
        new_q = await self.refine_queries(an, good) if good else []
        jobs += [(f"kw:r{rnd}.{i}", oa.keyword_search(q, 50, **an.years)) for i, q in enumerate(new_q)]
        if not jobs:
            return 0
        new = await self.gather_channels(jobs)
        self.emit("expand", round=rnd, seeds=[s.title for s in seeds], refined_queries=new_q,
                  new_papers=new, pool=len(self.pool))
        return new

    def ranked(self, an: Analysis) -> list[Paper]:
        def tiebreak(p: Paper) -> float:
            if an.ranking == "recent":
                return p.year or 0
            if an.ranking == "influential":
                return np.log1p(p.cited_by)
            return p.sim or 0

        judged = [p for p in self.pool if (p.level or 0) >= 1 and self.in_scope(an, p)]
        return sorted(judged, key=lambda p: (-(p.level or 0), -(p.score or 0), -tiebreak(p)))


# ---------------------------------------------------------------------- graph
@dataclass
class Context:
    """Run-scoped dependencies, passed to every node through the LangGraph runtime (not part of the state)."""
    run: Run
    top_k: int


class State(TypedDict, total=False):
    query: str
    verify: bool
    analysis: Analysis
    rounds: int  # expansion rounds allowed for this query (0 unless diligent and intent "set")
    rnd: int  # expansion rounds done
    new: int  # papers added by the last expansion
    papers: list[dict]
    answer: dict | None
    cost: dict


async def analyze_node(state: State, runtime: Runtime[Context]) -> State:
    run = runtime.context.run
    an = await analyze(state["query"])
    run.emit("analyze", **an.to_dict())
    return {"analysis": an, "rounds": run.cfg.rounds if an.intent == "set" else 0, "rnd": 0}


async def retrieve_node(state: State, runtime: Runtime[Context]) -> State:
    await runtime.context.run.initial_retrieval(state["analysis"])
    return {}


async def judge_node(state: State, runtime: Runtime[Context]) -> State:
    run, rnd = runtime.context.run, state["rnd"]
    n = run.cfg.judge_initial if rnd == 0 else run.cfg.judge_per_round
    await run.judge_batch(state["analysis"], n, "initial" if rnd == 0 else f"r{rnd}")
    return {}


async def expand_node(state: State, runtime: Runtime[Context]) -> State:
    rnd = state["rnd"] + 1
    return {"rnd": rnd, "new": await runtime.context.run.expand(state["analysis"], rnd)}


async def rank_node(state: State, runtime: Runtime[Context]) -> State:
    ctx = runtime.context
    return {"papers": [p.to_dict() for p in ctx.run.ranked(state["analysis"])[: ctx.top_k]], "answer": None}


async def verify_node(state: State, runtime: Runtime[Context]) -> State:
    out = await verify_result({"query": state["query"], "mode": runtime.context.run.mode,
                               "analysis": state["analysis"].to_dict(), "papers": state["papers"]})
    runtime.context.run.emit("verify", **out["answer"])
    return {"papers": out["papers"], "answer": out["answer"]}


async def finish_node(state: State, runtime: Runtime[Context]) -> State:
    cost = METER.get().as_dict()
    runtime.context.run.emit("done", returned=len(state["papers"]), cost=cost)
    return {"cost": cost}


def _after_judge(state: State) -> str:
    return "expand" if state["rnd"] < state["rounds"] else "rank"


def _after_expand(state: State) -> str:
    return "judge" if state["new"] else "rank"


def _after_rank(state: State) -> str:
    return "verify" if state["verify"] else "finish"


def build_graph():
    g = StateGraph(State, context_schema=Context)
    g.add_node("analyze", analyze_node)
    g.add_node("retrieve", retrieve_node)
    g.add_node("judge", judge_node)
    g.add_node("expand", expand_node)
    g.add_node("rank", rank_node)
    g.add_node("verify", verify_node)
    g.add_node("finish", finish_node)
    g.add_edge(START, "analyze")
    g.add_edge("analyze", "retrieve")
    g.add_edge("retrieve", "judge")
    g.add_conditional_edges("judge", _after_judge, ["expand", "rank"])
    g.add_conditional_edges("expand", _after_expand, ["judge", "rank"])
    g.add_conditional_edges("rank", _after_rank, ["verify", "finish"])
    g.add_edge("verify", "finish")
    g.add_edge("finish", END)
    return g.compile()


GRAPH = build_graph()


async def find_papers(query: str, mode: str = "fast", emit: Emit | None = None, top_k: int = 100,
                      keep_pool: bool = False, verify: bool = False) -> Result:
    """verify=True adds the Part 3 stage (paperfinder.verify): full-text check of the top papers,
    non-compensatory re-ranking and a grounded answer / abstention in `Result.answer`.
    `emit` receives every trace event as the graph streams it."""
    token = METER.set(Meter())
    try:
        run = Run(query, mode)
        state: State = {}
        async for kind, chunk in GRAPH.astream({"query": query, "verify": verify}, context=Context(run, top_k),
                                               stream_mode=["custom", "values"]):
            if kind == "values":
                state = chunk
            elif emit and asyncio.iscoroutine(r := emit(chunk)):
                await r
        pool = None
        if keep_pool:
            pool = [{"key": p.key, "title": p.title, "year": p.year, "doi": p.doi, "arxiv": p.arxiv,
                     "openalex": p.openalex, "found_by": p.found_by, "sim": p.sim, "level": p.level,
                     "score": p.score} for p in run.pool]
        return Result(query=query, mode=mode, analysis=state["analysis"].to_dict(), papers=state["papers"],
                      trace=run.trace, cost=state["cost"], latency_s=round(time.monotonic() - run.t0, 2),
                      pool=pool, answer=state["answer"])
    finally:
        METER.reset(token)
