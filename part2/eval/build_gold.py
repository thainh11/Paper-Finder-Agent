#!/usr/bin/env python3
"""Build Part 2 gold sets (LitSearch, SPARBench, CompLit) with OpenAlex work ids.

Per gold paper, cheapest first:
  1. Semantic Scholar keyless batch (CorpusId / paperId / ARXIV:id) -> title, year, DOI, arXiv id.
  2. OpenAlex singleton lookups, free: doi:<doi> and doi:10.48550/arxiv.<id>. Every distinct W-id is kept
     (preprint and published records both count). A hit must not be a skip-type and must share the title.
  3. Only papers still without a W-id: OpenAlex title.search (10 credits). Accept hits with
     title_sim >= 0.93 and |year gap| <= 1.

Everything is cached under part2/eval/cache/ (s2.jsonl, openalex.jsonl). A rerun reads the cache and spends
~0 credits. Own spend is capped at CREDIT_CAP; title searches stop when the shared daily budget is low (exit 3),
and the outputs are still written with the papers marked budget_pending.

Outputs: part2/eval/gold/{litsearch,sparbench,complit}.jsonl and part2/eval/gold/REPORT.md.
Usage: python part2/eval/build_gold.py
"""
from __future__ import annotations

import ast
import json
import os
import random
import re
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
FINDPAPER = HERE.parents[1]
PART1_DATA = FINDPAPER / "part1" / "data"
SRC = PART1_DATA / "sources"
CACHE_DIR = HERE / "cache"
GOLD_DIR = HERE / "gold"

CREDIT_CAP = 1500        # this build's own OpenAlex spend ceiling (declared costs)
MIN_REMAINING = 500      # never spend below this on the shared daily OpenAlex budget
TITLE_SIM_SEARCH = 0.93
TITLE_SIM_IDENT = 0.75   # sanity bar for DOI/arXiv singleton hits (guards against a wrong DOI)
YEAR_TOL = 1
OA_URL = "https://api.openalex.org"
OA_SELECT = "id,display_name,publication_year,doi,ids,type,cited_by_count"
SKIP_TYPES = {"supplementary-materials", "peer-review", "paratext", "erratum", "retraction", "libguides"}
S2_URL = "https://api.semanticscholar.org/graph/v1/paper/batch"
S2_FIELDS = "paperId,corpusId,title,year,externalIds"
PAUSE = 0.12
PROBE_PATH = "works/doi:10.48550/arxiv.1709.00308"  # free singleton, used only to read x-ratelimit-remaining


# ------------------------------------------------------------------ small helpers
def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def title_sim(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, norm_title(a), norm_title(b)).ratio()


def clean_doi(d):
    if not d:
        return None
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", str(d).strip().lower()).rstrip(".")
    return d or None


def clean_arxiv(a):
    if not a:
        return None
    a = re.sub(r"^(arxiv:|https?://arxiv\.org/(abs|pdf)/)", "", str(a).strip(), flags=re.I)
    a = re.sub(r"v\d+$", "", a)
    return a or None


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def load_openalex_key() -> str | None:
    """Read OPENALEX_API_KEY from findpaper/.env line by line. Never sourced (PII_TERMS has unquoted spaces)."""
    if os.environ.get("OPENALEX_API_KEY"):
        return os.environ["OPENALEX_API_KEY"]
    env = FINDPAPER / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("OPENALEX_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


class Cache:
    """Append-only JSONL key -> value store; each put() is on disk before it returns."""

    def __init__(self, name: str):
        self.path = CACHE_DIR / f"{name}.jsonl"
        self.d: dict = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                if line.strip():
                    r = json.loads(line)
                    self.d[r["k"]] = r["v"]

    def __contains__(self, k):
        return k in self.d

    def __getitem__(self, k):
        return self.d[k]

    def put(self, k, v) -> None:
        self.d[k] = v
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps({"k": k, "v": v}, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ Semantic Scholar (keyless batch)
def s2_slim(p: dict) -> dict:
    ext = p.get("externalIds") or {}
    return {"s2_paper_id": p.get("paperId"), "s2_corpus_id": p.get("corpusId"), "title": p.get("title") or "",
            "year": p.get("year"), "doi": clean_doi(ext.get("DOI")), "arxiv": clean_arxiv(ext.get("ArXiv"))}


def s2_batch(ids: list[str], cache: Cache) -> None:
    """Cache one entry per id (None = not found). ids: 'CorpusId:n', 'ARXIV:x' or 40-hex paperId."""
    todo = [i for i in dict.fromkeys(ids) if i not in cache]
    for s in range(0, len(todo), 500):
        chunk = todo[s:s + 500]
        for attempt in range(15):
            r = requests.post(S2_URL, params={"fields": S2_FIELDS}, json={"ids": chunk}, timeout=120)
            if r.status_code == 200:
                break
            time.sleep(min(60, 5 * (attempt + 1)))
        else:
            raise RuntimeError(f"S2 batch failed (HTTP {r.status_code}); rerun later, finished chunks are cached")
        body = r.json()
        assert len(body) == len(chunk), "S2 batch length mismatch"
        for i, p in zip(chunk, body):
            cache.put(i, s2_slim(p) if p else None)
        print(f"  S2 batch: {s + len(chunk)}/{len(todo)} new ids", flush=True)


def s2_get(cache: Cache, key: str):
    return cache[key] if key in cache else None


# ------------------------------------------------------------------ OpenAlex
class OutOfBudget(RuntimeError):
    pass


class OpenAlex:
    def __init__(self, key: str | None):
        self.key = key
        self.cache = Cache("openalex")
        self.remaining: int | None = None   # last x-ratelimit-remaining header seen
        self.start_remaining: int | None = None
        self.declared_run = sum(v["cost_declared"] for v in self.cache.d.values())  # cumulative across runs (cap)
        self.hdr_run = 0                    # header-derived spend of live calls (includes other users of the key)
        self.live = 0

    def probe(self) -> None:
        """Free singleton, not cached: reads the shared budget header once per run."""
        q = {"select": "id"}
        if self.key:
            q["api_key"] = self.key
        r = requests.get(f"{OA_URL}/{PROBE_PATH}", params=q, timeout=60)
        h = r.headers.get("x-ratelimit-remaining")
        self.remaining = self.start_remaining = int(h) if h is not None else None

    def get(self, path: str, params: dict, cost: int):
        """Return (status, body). cost = declared credits: 0 singleton, 10 title search."""
        ck = path + "?" + "&".join(f"{k}={params[k]}" for k in sorted(params))
        if ck not in self.cache:
            if self.declared_run + cost > CREDIT_CAP:
                raise OutOfBudget(f"own cap of {CREDIT_CAP} credits reached")
            if cost and self.remaining is not None and self.remaining - cost < MIN_REMAINING:
                raise OutOfBudget(f"shared OpenAlex budget low ({self.remaining} credits left)")
            q = dict(params)
            if self.key:
                q["api_key"] = self.key
            for attempt in range(6):
                time.sleep(PAUSE)
                r = requests.get(f"{OA_URL}/{path}", params=q, timeout=60)
                if r.status_code in (200, 404):
                    break
                time.sleep(3 * (attempt + 1))
            else:
                raise RuntimeError(f"OpenAlex HTTP {r.status_code} for {path}")
            h = r.headers.get("x-ratelimit-remaining")
            new = int(h) if h is not None else None
            hdr = cost if (new is None or self.remaining is None) else max(0, self.remaining - new)
            self.cache.put(ck, {"status": r.status_code, "body": r.json() if r.status_code == 200 else None,
                                "cost_declared": cost, "spent_hdr": hdr, "remaining": new})
            self.declared_run += cost
            self.hdr_run += hdr
            self.live += 1
            if new is not None:
                self.remaining = new
        rec = self.cache[ck]
        return rec["status"], rec["body"]


def work_rec(w: dict) -> dict:
    ids = w.get("ids") or {}
    doi = clean_doi(w.get("doi"))
    arx = clean_arxiv(ids.get("arxiv"))
    if not arx and doi and doi.startswith("10.48550/arxiv."):
        arx = clean_arxiv(doi[len("10.48550/arxiv."):])
    return {"w": w["id"].rsplit("/", 1)[-1], "title": w.get("display_name") or "",
            "year": w.get("publication_year"), "doi": doi, "arxiv": arx, "type": w.get("type")}


def oa_singleton(oa: OpenAlex, doi: str):
    st, body = oa.get("works/doi:" + quote(doi, safe=":/()._-"), {"select": OA_SELECT}, cost=0)
    return body if st == 200 and body and body.get("id") else None


# ------------------------------------------------------------------ one gold paper
def make_paper(title, year, bench_doi, bench_arxiv, s2: dict | None) -> dict:
    s2 = s2 or {}
    doi = clean_doi(bench_doi) or s2.get("doi")
    arxiv = clean_arxiv(bench_arxiv) or s2.get("arxiv")
    cands = [clean_doi(bench_doi), s2.get("doi"), f"10.48550/arxiv.{arxiv}" if arxiv else None]
    return {"title": (title or s2.get("title") or "").strip(), "year": year or s2.get("year") or None,
            "doi": doi, "arxiv": arxiv, "s2_corpus_id": s2.get("s2_corpus_id"), "s2_paper_id": s2.get("s2_paper_id"),
            "doi_cands": list(dict.fromkeys(c for c in cands if c)),
            "openalex": [], "oa_title": {}, "via": [], "rejected": [], "status": "", "budget_pending": False}


def add_work(p: dict, rec: dict, via: str) -> None:
    if rec["type"] in SKIP_TYPES:
        p["rejected"].append(f"{rec['w']} type={rec['type']}")
        return
    if p["title"] and title_sim(rec["title"], p["title"]) < TITLE_SIM_IDENT:
        p["rejected"].append(f"{rec['w']} title_sim<{TITLE_SIM_IDENT}: {rec['title'][:80]}")
        return
    if rec["w"] not in p["openalex"]:
        p["openalex"].append(rec["w"])
        p["oa_title"][rec["w"]] = rec["title"]
        p["via"].append(via)
    p["doi"] = p["doi"] or rec["doi"]
    p["arxiv"] = p["arxiv"] or rec["arxiv"]


def phase_identifiers(p: dict, oa: OpenAlex) -> None:
    for d in p["doi_cands"]:
        rec = oa_singleton(oa, d)
        if rec:
            add_work(p, work_rec(rec), "arxiv_singleton" if d.startswith("10.48550/") else "doi_singleton")


def phase_title_search(p: dict, oa: OpenAlex) -> None:
    st, body = oa.get("works", {"filter": f"title.search:{norm_title(p['title'])}", "per_page": "10",
                                "select": OA_SELECT}, cost=10)
    if st != 200:
        return
    for w in (body or {}).get("results", []):
        rec = work_rec(w)
        if rec["type"] in SKIP_TYPES or title_sim(rec["title"], p["title"]) < TITLE_SIM_SEARCH:
            continue
        if p["year"] and rec["year"] and abs(p["year"] - rec["year"]) > YEAR_TOL:
            continue
        if rec["w"] not in p["openalex"]:
            p["openalex"].append(rec["w"])
            p["oa_title"][rec["w"]] = rec["title"]
            p["via"].append("title_search")
        p["doi"] = p["doi"] or rec["doi"]
        p["arxiv"] = p["arxiv"] or rec["arxiv"]


def gold_entry(p: dict) -> dict:
    return {"title": p["title"], "year": p["year"] or None, "doi": p["doi"], "arxiv": p["arxiv"],
            "s2_corpus_id": p["s2_corpus_id"], "s2_paper_id": p["s2_paper_id"], "openalex": p["openalex"],
            "resolved": bool(p["openalex"])}


# ------------------------------------------------------------------ calibration / part1 cross-reference
def paper_arxiv(paper) -> str | None:
    if isinstance(paper, str):
        try:
            paper = ast.literal_eval(paper)
        except (ValueError, SyntaxError):
            return None
    return clean_arxiv((paper or {}).get("arxiv"))


def calibration_map() -> dict[str, list[tuple[str, str, str | None]]]:
    """CompLit item id -> [(cid, label, arxiv)] from part1 judge_calibration*.jsonl (cid = CAL-POS|NEG-<item id>)."""
    out: dict[str, list] = {}
    for f in sorted(PART1_DATA.glob("judge_calibration*.jsonl")):
        for r in read_jsonl(f):
            m = re.match(r"^CAL-(POS|NEG)-(.+)$", r["cid"])
            if not m:
                raise ValueError(f"unexpected calibration cid {r['cid']}")
            out.setdefault(m.group(2), []).append((r["cid"], r["label"], paper_arxiv(r["paper"])))
    return out


def part1_sources() -> dict[tuple[str, str], dict]:
    """(bench, source_id) -> part1 query record. LitSearch row index, SPARBench 0-based index, CompLit item id."""
    out = {}
    for q in read_jsonl(PART1_DATA / "queries.jsonl"):
        src, sid = q.get("source", ""), str(q.get("source_id", ""))
        if src.startswith("litsearch/"):
            out[("litsearch", sid)] = q
        elif src == "sparbench":
            out[("sparbench", sid)] = q
        elif src.startswith("complit/"):
            out[("complit", sid)] = q
    return out


# ------------------------------------------------------------------ build
def build_records(df, spar: list[dict], complit: list[dict], s2c: Cache, cal: dict, p1: dict) -> dict:
    """Returns {bench: [record]}; record = {qid, bench, query, meta, papers:[internal paper dicts]}."""
    ls_ids = [f"CorpusId:{int(c)}" for cs in df.corpusids for c in cs]
    sp_ids = [a["paperID"] for s in spar for a in s["source_meta"]["answers"]]
    cl_ids = [f"ARXIV:{clean_arxiv(r['paper']['arxiv_id'])}" for r in complit
              if r["answerable"] and r["paper"].get("arxiv_id")]
    print("S2 lookups:", len(set(ls_ids)), "LitSearch,", len(set(sp_ids)), "SPARBench,", len(set(cl_ids)),
          "CompLit", flush=True)
    s2_batch(ls_ids + sp_ids + cl_ids, s2c)

    recs = {"litsearch": [], "sparbench": [], "complit": []}

    for idx, row in df.iterrows():
        ps = []
        for c in dict.fromkeys(int(x) for x in row.corpusids):
            s2 = s2_get(s2c, f"CorpusId:{c}")
            p = make_paper("", None, None, None, s2 or {"s2_corpus_id": c})
            if not s2:
                p["status"] = "s2_not_found"
            ps.append(p)
        src = p1.get(("litsearch", str(idx)))
        recs["litsearch"].append({
            "qid": f"litsearch-{idx:03d}", "bench": "litsearch", "query": row.query, "papers": ps,
            "meta": {"query_set": row.query_set, "specificity": int(row.specificity), "quality": int(row.quality),
                     "row_index": int(idx), "in_part1_queryset": src is not None,
                     "part1_qid": src["qid"] if src else None, "in_calibration": False},
            "part1_text_match": bool(src and src["query"] == row.query)})

    for i, s in enumerate(spar):
        ans = s["source_meta"]["answers"]
        ps = []
        for a in ans:
            y = int(a["year"]) if str(a.get("year") or "").strip().isdigit() else None
            ps.append(make_paper(a.get("title", ""), y, None, None, s2_get(s2c, a["paperID"])))
        src = p1.get(("sparbench", str(i)))
        recs["sparbench"].append({
            "qid": f"sparbench-{i:02d}", "bench": "sparbench", "query": s["question"], "papers": ps,
            "meta": {"published_time": s["source_meta"].get("published_time"), "n_answers": len(ans),
                     "in_part1_queryset": src is not None, "part1_qid": src["qid"] if src else None,
                     "in_calibration": False},
            "part1_text_match": bool(src and src["query"] == s["question"])})

    for r in complit:
        pap = r["paper"]
        cid = r["id"]
        src = p1.get(("complit", cid))
        cal_hits = cal.get(cid, [])
        survey = r.get("survey") or {}
        meta = {"setting": r["setting"], "domain": r["domain"], "answerable": bool(r["answerable"]),
                "intent_type": (r.get("intent") or {}).get("type"), "n_constraints": r.get("n_constraints"),
                "constraints": [{k: c.get(k) for k in ("source", "field", "value", "evidence_level")}
                                for c in r.get("constraints", [])],
                "survey": {"arxiv": survey.get("arxiv_id"), "title": survey.get("title")},
                "in_part1_queryset": src is not None, "part1_qid": src["qid"] if src else None,
                "in_calibration": bool(cal_hits)}
        if r["answerable"]:
            arx = clean_arxiv(pap.get("arxiv_id"))
            s2 = s2_get(s2c, f"ARXIV:{arx}") if arx else None
            ps = [make_paper(pap["title"], pap.get("year"), pap.get("doi"), arx, s2)]
        else:
            ps = []
            meta["unmet"] = r.get("unmet")
            meta["nearest_paper"] = {"arxiv": clean_arxiv(pap.get("arxiv_id")), "title": pap.get("title"),
                                     "year": pap.get("year"), "doi": clean_doi(pap.get("doi"))}
        recs["complit"].append({"qid": cid, "bench": "complit", "query": r["question"], "papers": ps, "meta": meta,
                                "part1_text_match": bool(src and src["query"] == r["question"])})
    return recs


def write_gold(recs: dict) -> dict:
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    counts = {}
    for bench, rs in recs.items():
        counts[bench] = len(rs)
        with (GOLD_DIR / f"{bench}.jsonl").open("w") as f:
            for r in rs:
                obj = {"qid": r["qid"], "bench": r["bench"], "query": r["query"], "meta": r["meta"],
                       "gold": [gold_entry(p) for p in r["papers"]]}
                f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    return counts


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "n/a"


def make_report(recs: dict, oa: OpenAlex, cal_stats: dict, search_stats: dict, spot: dict) -> str:
    L = ["# Part 2 gold sets: build report\n",
         "Generated by `part2/eval/build_gold.py` (rerunnable; reads `cache/`). Outputs: `litsearch.jsonl` (597 queries), "
         "`sparbench.jsonl` (50), `complit.jsonl` (870: 350 standard, 220 implicit, 300 unmet).\n",
         "Resolution per gold paper: S2 keyless batch (CorpusId / paperId / ARXIV:id) -> OpenAlex DOI singleton and "
         "arXiv-DOI singleton (free) -> OpenAlex title.search only if no W-id (10 credits; accept title_sim >= 0.93, "
         "|year gap| <= 1; skip supplementary-materials/peer-review/paratext/erratum/retraction/libguides). "
         "A DOI/arXiv singleton hit is rejected if its title has similarity < 0.75 to the gold title.\n",
         "`resolved` = at least one OpenAlex W-id. `openalex` holds every distinct W-id found (preprint and published "
         "records). For CompLit, gold = the target paper of each answerable item; unmet items have `gold: []` and "
         "`meta.nearest_paper` holds the file's target.\n",
         "## Summary\n",
         "| metric | LitSearch | SPARBench | CompLit (answerable) |",
         "|---|---|---|---|"]
    stats = {}
    for bench in ("litsearch", "sparbench", "complit"):
        ps = [p for r in recs[bench] for p in r["papers"]]
        stats[bench] = {
            "lines": len(recs[bench]), "n": len(ps),
            "w": sum(1 for p in ps if p["openalex"]),
            "doi": sum(1 for p in ps if p["doi"]),
            "arxiv": sum(1 for p in ps if p["arxiv"]),
            "unres": sum(1 for p in ps if not p["openalex"]),
            "pending": sum(1 for p in ps if p["budget_pending"] and not p["openalex"]),
            "s2_missing": sum(1 for p in ps if p["status"] == "s2_not_found"),
            "no_title": sum(1 for p in ps if not p["title"]),
            "multi": sum(1 for p in ps if len(p["openalex"]) > 1),
            "ident": sum(1 for p in ps if p["openalex"] and "title_search" not in p["via"]),
            "title_only": sum(1 for p in ps if p["openalex"] and set(p["via"]) == {"title_search"}),
            "rejected": sum(len(p["rejected"]) for p in ps),
        }
    rows = [("query lines", "lines"), ("gold papers", "n"), ("with >=1 OpenAlex W-id", "w"),
            ("with DOI", "doi"), ("with arXiv id", "arxiv"), ("unresolved (no W-id)", "unres"),
            ("  of which budget_pending (title search not run)", "pending"),
            ("  of which S2 record not found", "s2_missing"), ("  of which no title", "no_title"),
            ("papers with >1 W-id (duplicate records)", "multi"),
            ("resolved by DOI/arXiv singleton", "ident"), ("resolved only by title search", "title_only"),
            ("singleton hits rejected by title check", "rejected")]
    benches = ("litsearch", "sparbench", "complit")
    for label, key in rows:
        vals = []
        for b in benches:
            v = stats[b][key]
            if key in ("w", "doi", "arxiv"):
                vals.append(f"{v} ({pct(v, stats[b]['n'])})")
            else:
                vals.append(str(v))
        L.append(f"| {label} | " + " | ".join(vals) + " |")
    L.append("")

    L.append("## OpenAlex credits\n")
    L.append(f"- Shared budget header: {oa.start_remaining} at start of this run, {oa.remaining} at end.")
    L.append(f"- Declared credits spent, cumulative over all runs (cache): {oa.declared_run} of {CREDIT_CAP} cap. "
             f"Live OpenAlex calls this run: {oa.live}; header-derived spend this run: {oa.hdr_run} "
             "(includes any concurrent use of the same key by other agents).")
    L.append(f"- Title searches run this run: {search_stats['searched']}; skipped (cap or budget): "
             f"{search_stats['skipped']}.")
    L.append(f"- Cumulative in cache (all runs): declared {search_stats['cum_declared']} credits; header-derived "
             f"{search_stats['cum_hdr']}. A rerun with a warm cache spends 0 credits.")
    L.append(f"- Own cap: {CREDIT_CAP} credits. Stop threshold on the shared budget: {MIN_REMAINING} remaining.\n")

    L.append("## CompLit calibration and part1 cross-check\n")
    p1_counts = {b: sum(1 for r in recs[b] if r["meta"]["in_part1_queryset"]) for b in benches}
    L.append(f"- Part1 queries mapped by id: LitSearch {p1_counts['litsearch']}, SPARBench {p1_counts['sparbench']}, "
             f"CompLit {p1_counts['complit']} lines. Text mismatches against part1 queries.jsonl: "
             f"{cal_stats['text_mismatch']}.")
    L.append(f"- Calibration: {cal_stats['cids']} cids cover {cal_stats['items']} CompLit items "
             f"({cal_stats['items_in_file']} found in complit sources; in_calibration=true on "
             f"{cal_stats['flagged']} lines). Positive calibration cids whose paper arXiv id equals the item's target: "
             f"{cal_stats['pos_match']}/{cal_stats['pos_total']}.\n")

    L.append("## Spot checks (gold title vs OpenAlex display_name, 5 per benchmark, seed 20261126)\n")
    for bench in benches:
        L.append(f"### {bench}\n")
        L.append("| qid | gold title | OpenAlex display_name | title_sim | W-id(s) |")
        L.append("|---|---|---|---|---|")
        for qid, gt, dn, sim, ws in spot[bench]:
            L.append(f"| {qid} | {gt.replace('|', '/')[:110]} | {dn.replace('|', '/')[:110]} | {sim:.3f} | "
                     f"{', '.join(ws)} |")
        L.append("")

    L.append("## Unresolved examples\n")
    for bench in benches:
        ex = [(r["qid"], p["title"]) for r in recs[bench] for p in r["papers"] if not p["openalex"]][:6]
        L.append(f"- {bench}: " + ("; ".join(f"{q}: {t[:90]}" for q, t in ex) if ex else "none"))
    L.append("")
    L.append("## Notes\n")
    L.append("- SPARBench gold = all `source_meta.answers` entries (the `answer` field lists the same titles).")
    L.append("- qid: LitSearch = row index (0-based, `litsearch-NNN`); SPARBench = 0-based index into "
             "spar_bench.jsonl (`sparbench-NN`, equals part1 source_id); CompLit = item id.")
    L.append("- CompLit unmet items: no OpenAlex lookup (no gold). `meta.nearest_paper` is the file's target paper.")
    L.append("- Duplicate S2 ids across SPARBench questions are fetched once (cache).")
    return "\n".join(L) + "\n"


def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    s2c = Cache("s2")
    oa = OpenAlex(load_openalex_key())
    oa.probe()
    print(f"OpenAlex budget at start: {oa.start_remaining}", flush=True)

    df = pd.read_parquet(SRC / "litsearch_query.parquet")
    spar = read_jsonl(SRC / "spar_bench.jsonl")
    complit = []
    for setting in ("standard", "implicit", "unmet"):
        complit += read_jsonl(SRC / f"complit_{setting}.jsonl")
    assert len(df) == 597 and len(spar) == 50 and len(complit) == 870, (len(df), len(spar), len(complit))

    cal = calibration_map()
    p1 = part1_sources()
    recs = build_records(df, spar, complit, s2c, cal, p1)
    all_papers = [p for rs in recs.values() for r in rs for p in r["papers"]]

    # ---- phase A: identifiers (free singletons)
    for p in all_papers:
        phase_identifiers(p, oa)
    print(f"identifier phase done; live OpenAlex calls {oa.live}", flush=True)

    # ---- phase B: title search for papers without a W-id, interleaved across benchmarks under the cap
    pending = {b: [p for r in recs[b] for p in r["papers"] if not p["openalex"] and p["title"]] for b in recs}
    queue = []
    for i in range(max(len(v) for v in pending.values())):
        for b in ("litsearch", "sparbench", "complit"):
            if i < len(pending[b]):
                queue.append(pending[b][i])
    print(f"title-search candidates: {len(queue)}", flush=True)
    searched = skipped = 0
    budget_stop = False
    for p in queue:
        if budget_stop:
            p["budget_pending"] = True
            skipped += 1
            continue
        try:
            phase_title_search(p, oa)
            searched += 1
            if searched % 25 == 0:
                print(f"  title searches {searched}; live {oa.live}; shared budget {oa.remaining}", flush=True)
        except OutOfBudget as e:
            budget_stop = True
            p["budget_pending"] = True
            skipped += 1
            print(f"STOP: {e}", flush=True)
    for p in all_papers:
        if not p["openalex"] and p["title"] and not p["budget_pending"]:
            p["status"] = p["status"] or "searched_no_match"

    cum_decl = sum(v["cost_declared"] for v in oa.cache.d.values())
    cum_hdr = sum(v["spent_hdr"] for v in oa.cache.d.values())
    search_stats = {"searched": searched, "skipped": skipped, "cum_declared": cum_decl, "cum_hdr": cum_hdr}

    # ---- calibration / part1 stats
    complit_by_id = {r["id"]: r for r in complit}
    pos_total = sum(1 for v in cal.values() for _, lab, _ in v if lab == "positive")
    pos_match = 0
    for k, v in cal.items():
        item = complit_by_id.get(k)
        for _, lab, a in v:
            if lab == "positive" and item and item["answerable"] and a == clean_arxiv(item["paper"]["arxiv_id"]):
                pos_match += 1
    cal_stats = {"cids": sum(len(v) for v in cal.values()), "items": len(cal),
                 "items_in_file": sum(1 for k in cal if k in complit_by_id),
                 "flagged": sum(1 for r in recs["complit"] if r["meta"]["in_calibration"]),
                 "pos_match": pos_match, "pos_total": pos_total,
                 "text_mismatch": sum(1 for rs in recs.values() for r in rs
                                      if r["meta"]["in_part1_queryset"] and not r["part1_text_match"])}

    # ---- spot checks (deterministic); titles come from the search/singleton records already fetched
    rng = random.Random(20261126)
    spot = {}
    for b in ("litsearch", "sparbench", "complit"):
        cands = [(r["qid"], p) for r in recs[b] for p in r["papers"] if p["openalex"] and p["title"]]
        rows = []
        for qid, p in rng.sample(cands, min(5, len(cands))):
            w = p["openalex"][0]
            dn = p["oa_title"][w]
            rows.append((qid, p["title"], dn, title_sim(dn, p["title"]), p["openalex"]))
        spot[b] = rows

    counts = write_gold(recs)
    (GOLD_DIR / "REPORT.md").write_text(make_report(recs, oa, cal_stats, search_stats, spot))
    print("wrote", counts, "and REPORT.md", flush=True)
    print(f"own OpenAlex: live {oa.live}, declared {oa.declared_run}, header {oa.hdr_run}; "
          f"remaining {oa.remaining}", flush=True)
    return 3 if budget_stop else 0


if __name__ == "__main__":
    sys.exit(main())
