"""Normalize displayed results and gold papers to canonical OpenAlex work ids (PROTOCOL.md §5).

Resolution order for one paper (cheapest first; OpenAlex singleton lookups are free, any search costs
10 credits of the 10 000/day budget):
  1. arXiv id in the URL  -> OpenAlex doi:10.48550/arXiv.<id>
  2. DOI in the URL       -> OpenAlex doi:<doi>
  3. Crossref title match -> DOI -> OpenAlex doi:<doi>          (free)
  4. OpenAlex title.search                                      (10 credits, budgeted)
  5. otherwise            -> synthetic id "U:<hash of normalized title>" (kept, judged on title only)
Preprint and published versions are merged: works sharing a normalized title map to the member with the
most citations (canonical id). Everything is cached on disk; rerunning continues after an out-of-budget stop.

Usage: python scripts/normalize.py [--no-search]      (exit code 3 = out of OpenAlex budget, rerun later)
Outputs: data/norm/results.json  {run_id: [{rank, w, title}]}
         data/norm/gold.json     {qid: {type, papers:[W], near_miss, unresolved:[title]}}
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time

import requests

from common import (CACHE, DATA, DiskCache, OpenAlex, WORK_FIELDS, load_queries, load_runs, norm_title, sha,
                    title_sim, work_record, write_json)

S2_ID = re.compile(r"CorpusId:(\d+)")
ARXIV_URL = re.compile(r"arxiv\.org/(?:abs|pdf|html)/([a-z\-]+(?:\.[A-Z]{2})?/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?", re.I)
DOI_RE = re.compile(r"(10\.\d{4,9}/[^\s\"<>?#]+)")
MIN_SIM_TITLE, MIN_SIM_CROSSREF, MAX_YEAR_GAP = 0.90, 0.93, 2
# OpenAlex records that are never the paper a user is looking for (and are hidden from id-list filters)
SKIP_TYPES = {"supplementary-materials", "peer-review", "paratext", "erratum", "retraction", "libguides"}


class Resolver:
    def __init__(self, allow_search: bool = True, oa: OpenAlex | None = None):
        self.oa = oa or OpenAlex()
        self.allow_search = allow_search
        self.works = DiskCache(CACHE / "works.jsonl")        # W -> work record
        self.resolved = DiskCache(CACHE / "resolve.jsonl")   # hint-hash -> {w, via}
        self.mailto = os.environ.get("CROSSREF_MAILTO", "")
        self.s2 = DiskCache(CACHE / "s2_corpus.jsonl")       # S2 CorpusId -> {doi, arxiv, title, year} or None

    def s2_prefetch(self, corpus_ids: list[str], attempts: int = 8) -> None:
        """Asta links are S2 CorpusIds. One batch call per 500 ids gives DOI/arXiv ids, which OpenAlex resolves for free."""
        todo = [c for c in dict.fromkeys(corpus_ids) if c not in self.s2]
        for i in range(0, len(todo), 500):
            chunk = todo[i:i + 500]
            for k in range(attempts):
                r = requests.post("https://api.semanticscholar.org/graph/v1/paper/batch", timeout=90,
                                  params={"fields": "corpusId,title,year,externalIds"},
                                  json={"ids": [f"CorpusId:{c}" for c in chunk]},
                                  headers={"x-api-key": os.environ["S2_API_KEY"]} if os.environ.get("S2_API_KEY") else {})
                if r.status_code == 200:
                    got = {str(p["corpusId"]): p for p in r.json() if p}
                    for c in chunk:
                        p = got.get(c)
                        ext = (p or {}).get("externalIds") or {}
                        self.s2.set(c, {"doi": (ext.get("DOI") or "").lower() or None, "arxiv": ext.get("ArXiv"),
                                        "title": p["title"], "year": p.get("year")} if p else None)
                    break
                time.sleep(5 * (k + 1))
            else:
                print("WARNING: Semantic Scholar batch lookup failed; those papers fall back to title resolution")
                return

    # ---- primitives
    def _store(self, w: dict) -> str:
        rec = work_record(w)
        if rec["w"] not in self.works:
            self.works.set(rec["w"], rec)
        return rec["w"]

    def by_doi(self, doi: str) -> str | None:
        w = self.oa.get(f"works/doi:{doi}", cost=0, select=WORK_FIELDS)
        return self._store(w) if w and "id" in w else None

    def by_id(self, wid: str) -> str | None:
        if wid in self.works:
            return wid
        w = self.oa.get(f"works/{wid}", cost=0, select=WORK_FIELDS)
        return self._store(w) if w and "id" in w else None

    def crossref_doi(self, title: str, year: int | None) -> str | None:
        try:
            r = requests.get("https://api.crossref.org/works", timeout=30, params={
                "query.bibliographic": title, "rows": 3, "select": "DOI,title,issued",
                **({"mailto": self.mailto} if self.mailto else {})})
            items = r.json()["message"]["items"] if r.status_code == 200 else []
        except (requests.RequestException, ValueError, KeyError):
            return None
        best = max(items, key=lambda it: title_sim((it.get("title") or [""])[0], title), default=None)
        if not best or title_sim((best.get("title") or [""])[0], title) < MIN_SIM_CROSSREF:
            return None
        y = ((best.get("issued") or {}).get("date-parts") or [[None]])[0][0]
        return best["DOI"] if not (year and y and abs(year - y) > MAX_YEAR_GAP) else None

    def title_search(self, title: str, year: int | None) -> str | None:
        res = self.oa.get("works", cost=10, filter=f"title.search:{norm_title(title)}", per_page=5, select=WORK_FIELDS)
        cands = [w for w in (res or {}).get("results", [])
                 if w.get("type") not in SKIP_TYPES and title_sim(w["display_name"], title) >= MIN_SIM_TITLE
                 and not (year and w.get("publication_year") and abs(year - w["publication_year"]) > MAX_YEAR_GAP)]
        best = max(cands, key=lambda w: (title_sim(w["display_name"], title), w.get("cited_by_count") or 0), default=None)
        return self._store(best) if best else None

    # ---- one paper
    def resolve(self, title: str = "", url: str = "", year: int | None = None, doi: str = "",
                arxiv: str = "", openalex: str = "") -> dict:
        sm = S2_ID.search(url or "")
        if sm and (info := self.s2.get(sm.group(1))):
            doi, arxiv = doi or info["doi"] or "", arxiv or info["arxiv"] or ""
            title, year = title or info["title"], year or info["year"]
        m = ARXIV_URL.search(url or "")
        arxiv = arxiv or (m.group(1) if m else "")
        doi = doi or (DOI_RE.search(url or "").group(1).rstrip(".,;)") if DOI_RE.search(url or "") else "")
        key = sha(norm_title(title), arxiv, doi.lower(), openalex)
        if key in self.resolved:
            return self.resolved.get(key)
        out = None
        if openalex and (w := self.by_id(openalex)):
            out = {"w": w, "via": "given"}
        elif arxiv and (w := self.by_doi(f"10.48550/arXiv.{arxiv}")):
            out = {"w": w, "via": "arxiv_id"}
        elif doi and (w := self.by_doi(doi.lower())):
            out = {"w": w, "via": "doi"}
        elif title and (d := self.crossref_doi(title, year)) and (w := self.by_doi(d.lower())):
            out = {"w": w, "via": "crossref"}
        elif title and self.allow_search and (w := self.title_search(title, year)):
            out = {"w": w, "via": "oa_title"}
        elif title and not self.allow_search:
            return {"w": None, "via": "pending"}  # not cached: a later run with search enabled may resolve it
        if out is None:
            out = {"w": f"U:{sha(norm_title(title))}" if title else None, "via": "unresolved"}
        self.resolved.set(key, out)
        return out

    # ---- version merging
    def canon_map(self) -> dict[str, str]:
        groups: dict[str, list[dict]] = {}
        for rec in self.works.d.values():
            groups.setdefault(norm_title(rec["title"]), []).append(rec)
        out = {}
        for recs in groups.values():
            best = max(recs, key=lambda r: (r["cites"], r["w"]))["w"]
            out.update({r["w"]: best for r in recs})
        return out


def gold_entries(q: dict) -> tuple[str, list[dict], dict | None]:
    g = q["gold"]
    return g["type"], g.get("papers", []), g.get("near_miss")


def paper_hints(p: dict) -> dict:
    return {"title": p.get("title") or "", "year": p.get("year"), "doi": p.get("doi") or "",
            "arxiv": p.get("arxiv") or p.get("arxiv_id") or "", "openalex": p.get("openalex") or ""}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-search", action="store_true", help="skip the credit-costing OpenAlex title search")
    args = ap.parse_args()
    rs = Resolver(allow_search=not args.no_search)
    queries = load_queries()
    gold, results, stopped = {}, {}, None
    try:
        for qid, q in queries.items():
            typ, papers, near = gold_entries(q)
            resolved = [rs.resolve(**paper_hints(p)) for p in papers]
            entry = {"type": typ, "w": [r["w"] for r in resolved if r["w"] and not r["w"].startswith("U:")],
                     "unresolved": [p.get("title") for p, r in zip(papers, resolved)
                                    if not r["w"] or r["w"].startswith("U:")], "near_miss": None}
            if near:
                r = rs.resolve(**paper_hints(near))
                entry["near_miss"] = r["w"]
            gold[qid] = entry
        runs = load_runs()
        rs.s2_prefetch([m.group(1) for r in runs for res in r.get("results", [])
                        for m in [S2_ID.search(res.get("url") or "")] if m])
        for run in runs:
            rows = []
            for res in run.get("results", []):
                r = rs.resolve(title=res.get("title") or "", url=res.get("url") or "", year=res.get("year"))
                rows.append({"rank": res["rank"], "title": res.get("title"), "w": r["w"], "via": r["via"]})
            results[run["run_id"]] = rows
    except OpenAlex.OutOfBudget as e:
        stopped = str(e)
    canon = rs.canon_map()
    fix = lambda w: canon.get(w, w) if w else w  # noqa: E731
    for g in gold.values():
        g["w"] = sorted({fix(w) for w in g["w"]})
        g["near_miss"] = fix(g["near_miss"])
    for rows in results.values():
        for r in rows:
            r["w"] = fix(r["w"])
    write_json(DATA / "norm" / "gold.json", gold)
    write_json(DATA / "norm" / "results.json", results)
    via = {}
    for rows in results.values():
        for r in rows:
            via[r["via"]] = via.get(r["via"], 0) + 1
    print(f"gold: {len(gold)} queries | runs: {len(results)} | resolution paths: {via} | OpenAlex credits spent ~{rs.oa.spent}"
          f", remaining {rs.oa.remaining}")
    if stopped:
        print("STOPPED:", stopped)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
