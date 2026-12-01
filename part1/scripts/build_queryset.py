"""Build the Part 1 query set (60 queries) reproducibly.

Sources (all ungated, downloaded once into data/sources/):
  - LitSearch (princeton-nlp/LitSearch, MIT): query parquet + corpus titles
  - SPARBench (xiaofengShi/SPAR, MIT): benchmark/spar_bench.jsonl
  - CompLit (dayoon/CompLit, CC BY 4.0): standard / implicit / unmet
  - Hand-written queries: data/own_queries.json

Output: data/queries.jsonl (one JSON object per query) and a stratum summary on stdout.
Rubrics and Google Scholar keyword formulations (data/rubrics.json) are merged if present.

Usage: python scripts/build_queryset.py [--seed 20261123]
"""
from __future__ import annotations

import argparse
import json
import random
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SRC = DATA / "sources"

SOURCES = {
    "litsearch_query.parquet": "https://huggingface.co/datasets/princeton-nlp/LitSearch/resolve/main/query/full-00000-of-00001.parquet",
    "spar_bench.jsonl": "https://raw.githubusercontent.com/xiaofengShi/SPAR/master/benchmark/spar_bench.jsonl",
    "complit_standard.jsonl": "https://huggingface.co/datasets/dayoon/CompLit/resolve/main/data/standard.jsonl",
    "complit_implicit.jsonl": "https://huggingface.co/datasets/dayoon/CompLit/resolve/main/data/implicit.jsonl",
    "complit_unmet.jsonl": "https://huggingface.co/datasets/dayoon/CompLit/resolve/main/data/unmet.jsonl",
}

# SPARBench has no domain field; items 35-49 are biomedical (inspected manually), 0-34 are CS/AI.
SPAR_BIOMED_FROM = 35
STOPWORDS = {"the", "and", "for", "with", "from", "via", "into", "are", "can", "how", "use", "using", "that", "not"}
NON_CS_GROUPS = [("physics",), ("q-bio",), ("q-fin", "econ"), ("math", "stat")]


def fetch_sources() -> None:
    SRC.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        path = SRC / name
        if path.exists() and path.stat().st_size > 0:
            continue
        print(f"downloading {name}")
        r = requests.get(url, timeout=120)
        r.raise_for_status()
        path.write_bytes(r.content)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def title_sim(a: str, b: str) -> float:
    return SequenceMatcher(None, norm_title(a), norm_title(b)).ratio()


# ---------------------------------------------------------------- arXiv checks
ARXIV_API = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom"}


def _arxiv(params: dict) -> list[dict]:
    time.sleep(3.1)  # arXiv API etiquette: <= 1 request / 3 s
    r = requests.get(ARXIV_API, params=params, timeout=60)
    r.raise_for_status()
    out = []
    for e in ET.fromstring(r.text).findall("a:entry", NS):
        out.append({
            "arxiv": e.find("a:id", NS).text.rsplit("/", 1)[-1].split("v")[0],
            "title": " ".join(e.find("a:title", NS).text.split()),
            "year": int(e.find("a:published", NS).text[:4]),
        })
    return out


def _openalex_title(title: str) -> dict | None:
    """Best OpenAlex match for a title (title.search filter), or None."""
    r = requests.get("https://api.openalex.org/works", timeout=60, params={
        "filter": f"title.search:{norm_title(title)}", "per_page": 5,
        "select": "id,display_name,publication_year,doi,ids"})
    r.raise_for_status()
    best = max(r.json()["results"], key=lambda w: title_sim(w["display_name"], title), default=None)
    if not best or title_sim(best["display_name"], title) < 0.9:
        return None
    return {"openalex": best["id"].rsplit("/", 1)[-1], "title": best["display_name"],
            "year": best["publication_year"], "doi": best.get("doi")}


def resolve_paper(p: dict) -> dict:
    """Verify a hand-entered paper exists: arXiv id vs title, else arXiv title search, else OpenAlex."""
    p = dict(p)
    if p.get("arxiv"):
        hits = _arxiv({"id_list": p["arxiv"]})
        ok = bool(hits) and title_sim(hits[0]["title"], p["title"]) >= 0.85
        p["resolved"] = {"via": "arxiv_id", "ok": ok, **(hits[0] if hits else {})}
        return p
    # arXiv's title index drops stopwords, and a quoted stopword term matches nothing.
    terms = [w for w in norm_title(p["title"]).split() if len(w) > 2 and w not in STOPWORDS][:6]
    hits = _arxiv({"search_query": " AND ".join(f"ti:{w}" for w in terms), "max_results": 5})
    best = max(hits, key=lambda h: title_sim(h["title"], p["title"]), default=None)
    if best and title_sim(best["title"], p["title"]) >= 0.9:
        p["arxiv"] = best["arxiv"]
        p["resolved"] = {"via": "arxiv_title", "ok": True, **best}
    elif oa := _openalex_title(p["title"]):
        p["resolved"] = {"via": "openalex_title", "ok": True, **oa}
    else:
        p["resolved"] = {"via": "arxiv+openalex", "ok": False}
    return p


def s2_titles(corpus_ids: list[int], attempts: int = 8) -> dict[int, dict]:
    """CorpusId -> {title, year, arxiv, doi} via the S2 batch endpoint (works without a key, with backoff)."""
    body = {"ids": [f"CorpusId:{c}" for c in corpus_ids]}
    for k in range(attempts):
        r = requests.post("https://api.semanticscholar.org/graph/v1/paper/batch",
                          params={"fields": "corpusId,title,year,externalIds"}, json=body, timeout=60)
        if r.status_code == 200:
            out = {}
            for p in r.json():
                if p:
                    ext = p.get("externalIds") or {}
                    out[p["corpusId"]] = {"title": p["title"], "year": p.get("year"),
                                          "arxiv": ext.get("ArXiv"), "doi": ext.get("DOI")}
            return out
        time.sleep(5 * (k + 1))
    print("WARNING: S2 batch lookup failed; LitSearch gold titles left empty")
    return {}


# ---------------------------------------------------------------- sampling
def sample_litsearch(rng: random.Random) -> list[dict]:
    q = pd.read_parquet(SRC / "litsearch_query.parquet")
    hq = q[q.quality == 2]

    def pick(df: pd.DataFrame, n: int) -> list[int]:
        idx = list(df.index)
        rng.shuffle(idx)
        return idx[:n]

    picks = []
    spec = hq[hq.specificity == 1]
    # 2 author-written + 2 inline-citation specific questions (known-item by description)
    picks += [("NAV", "description", i) for i in pick(spec[spec.query_set.str.startswith("manual")], 2)]
    picks += [("NAV", "description", i) for i in pick(spec[spec.query_set.str.startswith("inline")], 2)]
    # 4 broad questions (set-finding, partial gold)
    picks += [("SEM", "broad", i) for i in pick(hq[hq.specificity == 0], 4)]

    meta = s2_titles(sorted({int(c) for _, _, i in picks for c in q.loc[i].corpusids}))
    out = []
    for cat, sub, i in picks:
        row = q.loc[i]
        out.append({
            "qid": f"LS-{i:03d}", "category": cat, "subtype": sub, "domain": "cs",
            "source": f"litsearch/{row.query_set}", "source_id": int(i), "query": row["query"],
            "challenge": "LitSearch high-quality " + ("specific" if row.specificity else "broad") + " question",
            "gold": {"type": "exact" if cat == "NAV" else "partial",
                     "papers": [{"s2_corpusid": int(c), **meta.get(int(c), {"title": ""})} for c in row.corpusids]},
        })
    return out


def sample_sparbench(rng: random.Random) -> list[dict]:
    rows = read_jsonl(SRC / "spar_bench.jsonl")
    eligible = [i for i, r in enumerate(rows) if len(r["answer"]) >= 5]
    cs = [i for i in eligible if i < SPAR_BIOMED_FROM]
    bio = [i for i in eligible if i >= SPAR_BIOMED_FROM]
    rng.shuffle(cs)
    rng.shuffle(bio)
    out = []
    for i in cs[:3] + bio[:3]:
        r = rows[i]
        out.append({
            "qid": f"SPAR-{i:02d}", "category": "SEM", "subtype": "expert_set",
            "domain": "cs" if i < SPAR_BIOMED_FROM else "medicine",
            "source": "sparbench", "source_id": i, "query": r["question"],
            "challenge": "SPARBench expert-annotated set (annotation cut-off 2025-03-20)",
            "gold": {"type": "partial", "papers": [
                {"s2_paperid": a.get("paperID"), "title": a.get("title", "")}
                for a in r["source_meta"]["answers"]]},
        })
    return out


def _complit_gold(r: dict) -> dict:
    p = r["paper"]
    return {"arxiv": p.get("arxiv_id"), "doi": p.get("doi"), "title": p.get("title"), "year": p.get("year")}


def sample_complit(rng: random.Random) -> list[dict]:
    out = []
    std = read_jsonl(SRC / "complit_standard.jsonl")
    for group in NON_CS_GROUPS:  # one known-item query per non-CS domain group
        pool = [r for r in std if r["domain"] in group]
        r = rng.choice(pool)
        out.append({
            "qid": f"CL-{r['id']}", "category": "NAV", "subtype": "cross_domain", "domain": r["domain"],
            "source": "complit/standard", "source_id": r["id"], "query": r["question"],
            "challenge": f"long multi-constraint known-item query ({r['n_constraints']} constraints)",
            "gold": {"type": "exact", "papers": [_complit_gold(r)]},
            "constraints": r["constraints"],
        })
    imp = read_jsonl(SRC / "complit_implicit.jsonl")
    for pool in ([r for r in imp if r["domain"] == "cs"], [r for r in imp if r["domain"] != "cs"]):
        r = rng.choice(pool)
        out.append({
            "qid": f"CL-{r['id']}", "category": "HARD", "subtype": "implicit", "domain": r["domain"],
            "source": "complit/implicit", "source_id": r["id"], "query": r["question"],
            "challenge": "every constraint must be inferred (paper states it only implicitly)",
            "gold": {"type": "exact", "papers": [_complit_gold(r)]},
            "constraints": r["constraints"],
        })
    unmet = read_jsonl(SRC / "complit_unmet.jsonl")
    cs = [r for r in unmet if r["domain"] == "cs"]
    rng.shuffle(cs)
    chosen = cs[:3]
    for group in NON_CS_GROUPS[:3]:
        chosen.append(rng.choice([r for r in unmet if r["domain"] in group]))
    for r in chosen:
        out.append({
            "qid": f"CL-{r['id']}", "category": "UNMET", "subtype": "unmet", "domain": r["domain"],
            "source": "complit/unmet", "source_id": r["id"], "query": r["question"],
            "challenge": "no paper satisfies all constraints; correct behaviour is to say so",
            "gold": {"type": "abstain", "near_miss": _complit_gold(r), "unmet": r["unmet"]},
            "constraints": r["constraints"],
        })
    return out


def load_own() -> list[dict]:
    own = json.loads((DATA / "own_queries.json").read_text())["queries"]
    for q in own:
        q["source"] = "own"
        q["gold"]["papers"] = [resolve_paper(p) for p in q["gold"].get("papers", [])]
    return own


# ---------------------------------------------------------------- split
def assign_splits(queries: list[dict], rng: random.Random) -> None:
    """Stratified 50/50 dev/held-out split by (category, subtype); odd strata alternate."""
    strata = defaultdict(list)
    for q in queries:
        strata[(q["category"], q["subtype"])].append(q)
    flip = 0
    for key in sorted(strata):
        group = strata[key]
        rng.shuffle(group)
        for j, q in enumerate(group):
            q["split"] = "dev" if (j + flip) % 2 == 0 else "heldout"
        if len(group) % 2:
            flip ^= 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261123)
    args = ap.parse_args()

    fetch_sources()
    rng = random.Random(args.seed)
    queries = load_own() + sample_litsearch(rng) + sample_sparbench(rng) + sample_complit(rng)
    assign_splits(queries, rng)

    rub_path, gold_path = DATA / "rubrics.json", DATA / "meta_gold.json"
    rubrics = json.loads(rub_path.read_text()) if rub_path.exists() else {}
    meta_gold = json.loads(gold_path.read_text()) if gold_path.exists() else {}
    for q in queries:
        q.setdefault("recency", False)
        q["query_chars"] = len(q["query"])
        if q["qid"] in meta_gold:
            g = meta_gold[q["qid"]]
            q["gold"].update(papers=g["papers"], spec=g["spec"], openalex_filter=g["filter"],
                             computed_at=g["computed_at"])
        if q["qid"] in rubrics:
            r = rubrics[q["qid"]]
            q["rubric"] = r["criteria"]
            q["gs"] = {"query": r["gs_query"], "year_from": r["year_from"], "year_to": r["year_to"]}

    order = {"NAV": 0, "SEM": 1, "META": 2, "HARD": 3, "UNMET": 4}
    queries.sort(key=lambda q: (order[q["category"]], q["subtype"], q["qid"]))
    with open(DATA / "queries.jsonl", "w") as f:
        for q in queries:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")

    print(f"{len(queries)} queries -> {DATA / 'queries.jsonl'}")
    print(Counter((q["category"], q["split"]) for q in queries))
    print(Counter(q["subtype"] for q in queries))
    print("domains:", Counter(q["domain"] for q in queries))
    unresolved = [(q["qid"], p["title"]) for q in queries for p in q["gold"].get("papers", [])
                  if "resolved" in p and not p["resolved"]["ok"]]
    print("gold/seed titles not verified on arXiv:", unresolved)


if __name__ == "__main__":
    main()
