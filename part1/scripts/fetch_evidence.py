"""Neutral evidence per paper for the judge (PROTOCOL.md §5): metadata + abstract + full text.

Evidence never comes from the systems under test. Order: OpenAlex metadata/abstract; full text from arXiv
(if the work has an arXiv id) else the OpenAlex best open-access PDF. Full text is cleaned, the bibliography
is cut, and at most MAX_WORDS words are kept (calibrated policy, PROTOCOL.md D6-D8).
Evidence level: fulltext | abstract | none  (abstract/none are "weak evidence": judge verdicts are
reported separately, never used alone to conclude "not relevant").

Usage: python scripts/fetch_evidence.py --pool judging/pool/pool.json [--workers 4]
Per-paper files: cache/evidence/<W>.json ; PDFs: cache/pdfs/
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from common import CACHE, OpenAlex, ROOT, write_json

MAX_WORDS, PASSAGE_WORDS, MIN_FULLTEXT_WORDS = 15000, 120, 1500
META_FIELDS = ("id,display_name,publication_year,publication_date,doi,ids,cited_by_count,abstract_inverted_index,"
               "authorships,primary_location,best_oa_location,open_access")
EV_DIR, PDF_DIR = CACHE / "evidence", CACHE / "pdfs"
UA = {"User-Agent": "findpaper-research (academic evaluation; contact via OpenAlex account)"}
_arxiv_lock = threading.Lock()


def abstract_of(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


def meta_from(w: dict) -> dict:
    ids = w.get("ids") or {}
    loc = w.get("primary_location") or {}
    auth = []
    for a in (w.get("authorships") or [])[:25]:
        insts = "; ".join(i["display_name"] for i in a.get("institutions") or [])
        auth.append(f"{a['author']['display_name']} ({insts or 'n/a'})")
    best = w.get("best_oa_location") or {}
    return {"w": w["id"].rsplit("/", 1)[-1], "title": w["display_name"], "year": w.get("publication_year"),
            "date": w.get("publication_date"), "authors": "; ".join(auth),
            "venue": (loc.get("source") or {}).get("display_name") or "n/a",
            "cites": w.get("cited_by_count") or 0, "abstract": abstract_of(w.get("abstract_inverted_index")),
            "arxiv": (ids.get("arxiv") or "").rsplit("/abs/", 1)[-1] or None,
            "pdf_url": best.get("pdf_url") or None}


def clean_fulltext(txt: str) -> str:
    txt = re.sub(r"-\n(?=[a-z])", "", txt)
    txt = " ".join(txt.split())
    cut = [m.start() for m in re.finditer(r"\b(References|REFERENCES|Bibliography|BIBLIOGRAPHY)\b", txt)]
    cut = [c for c in cut if c > 0.6 * len(txt)]
    return txt[: cut[-1]] if cut else txt


def download_pdf(url: str, name: str, arxiv: bool) -> Path | None:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    pdf = PDF_DIR / f"{name}.pdf"
    if pdf.exists() and pdf.stat().st_size > 10_000:
        return pdf
    try:
        if arxiv:
            with _arxiv_lock:  # arXiv etiquette: serialize and pace
                r = requests.get(url, timeout=120, headers=UA)
                time.sleep(2.0)
        else:
            r = requests.get(url, timeout=120, headers=UA)
    except requests.RequestException:
        return None
    if r.status_code != 200 or not r.content.startswith(b"%PDF") or len(r.content) > 40_000_000:
        return None
    pdf.write_bytes(r.content)
    return pdf


def fulltext_of(meta: dict) -> str:
    cands = []
    if meta.get("arxiv"):
        cands.append((f"https://arxiv.org/pdf/{meta['arxiv']}", True))
    if meta.get("pdf_url"):
        cands.append((meta["pdf_url"], False))
    for url, is_arxiv in cands:
        pdf = download_pdf(url, meta["w"], is_arxiv)
        if pdf:
            txt = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, text=True).stdout
            txt = clean_fulltext(txt)
            if len(txt.split()) >= MIN_FULLTEXT_WORDS:
                return txt
    return ""


def passages_of(text: str) -> list[str]:
    w = text.split()[:MAX_WORDS]
    return [" ".join(w[i:i + PASSAGE_WORDS]) for i in range(0, len(w), PASSAGE_WORDS)]


def evidence_for(meta: dict) -> dict:
    txt = fulltext_of(meta)
    level = "fulltext" if txt else ("abstract" if meta["abstract"] else "none")
    ev = {k: meta[k] for k in ("w", "title", "year", "date", "authors", "venue", "cites", "abstract", "arxiv")}
    ev.update(level=level, passages=passages_of(txt) if txt else [], fetched_at=time.strftime("%Y-%m-%d"))
    return ev


def load_evidence(w: str) -> dict | None:
    p = EV_DIR / f"{w}.json"
    return json.loads(p.read_text()) if p.exists() else None


def fetch_many(ws: list[str], workers: int = 4, oa: OpenAlex | None = None) -> dict[str, dict]:
    """Ensure cache/evidence/<W>.json exists for every OpenAlex id in ws (synthetic U: ids are skipped)."""
    oa = oa or OpenAlex()
    todo = [w for w in dict.fromkeys(ws) if not w.startswith("U:") and not (EV_DIR / f"{w}.json").exists()]
    metas = {}
    for i in range(0, len(todo), 50):
        chunk = todo[i:i + 50]
        res = oa.get("works", cost=1, filter="openalex_id:" + "|".join(chunk), per_page=50, select=META_FIELDS)
        for w in (res or {}).get("results", []):
            m = meta_from(w)
            metas[m["w"]] = m
    for w in [w for w in todo if w not in metas]:  # some records (e.g. supplements) are hidden from id-list filters
        rec = oa.get(f"works/{w}", cost=0, select=META_FIELDS)
        if rec and "id" in rec:
            metas[w] = meta_from(rec)
    missing = [w for w in todo if w not in metas]
    if missing:
        print("WARNING: no OpenAlex record for", missing[:5], "..." if len(missing) > 5 else "")

    def one(m: dict) -> None:
        write_json(EV_DIR / f"{m['w']}.json", evidence_for(m))

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, metas.values()))
    return {w: load_evidence(w) for w in ws if not w.startswith("U:")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", required=True, help="pool.json from pool_and_judge.py pool")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    pool = json.loads(Path(args.pool).read_text())
    ws = sorted({w for papers in pool.values() for w in papers})
    t = time.time()
    got = fetch_many(ws, args.workers)
    lv = {}
    for e in got.values():
        if e:
            lv[e["level"]] = lv.get(e["level"], 0) + 1
    print(f"{len(ws)} papers in pool; evidence levels: {lv}; {time.time() - t:.0f}s; root={ROOT}")


if __name__ == "__main__":
    main()
