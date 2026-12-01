"""Build BLIND judge inputs for the calibration run (PROTOCOL.md §7).

Steps: arXiv abstract + PDF full text for every calibration paper -> drop bibliography ->
120-word passages -> per-criterion BM25 top-2 (same algorithm for every item, label-agnostic) ->
blind items with shuffled criteria, opaque ids, shuffled order. Labels go to a separate key
file that judges never see.

Items: 60 positives, 60 near-misses (CompLit), 100 random negatives (criteria of positive i
paired with the paper of positive j != i). Comparative constraints are dropped (§13 deviation 1).

Usage: python scripts/calib_evidence.py --key /tmp/lit/calib_key.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
PDF_DIR = Path("/tmp/lit/calib_pdfs")
NS = {"a": "http://www.w3.org/2005/Atom"}
STOP = set("a an the of and or in on for to with from by via as is are be that this these those at into "
           "over under not no it its their than then which while should must paper work method study uses "
           "use using show shows".split())
PASSAGE_WORDS, STRIDE, PER_CRITERION, MAX_PASSAGES = 120, 60, 2, 14
N_RANDOM_NEG = 100


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def toks(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", s.lower()) if t not in STOP and len(t) > 1]


# ------------------------------------------------------------------ fetching
def fetch_abstracts(ids: list[str]) -> dict[str, str]:
    out = {}
    for i in range(0, len(ids), 50):
        r = requests.get("https://export.arxiv.org/api/query",
                         params={"id_list": ",".join(ids[i:i + 50]), "max_results": 50}, timeout=120)
        r.raise_for_status()
        for e in ET.fromstring(r.text).findall("a:entry", NS):
            aid = re.sub(r"v\d+$", "", e.find("a:id", NS).text.split("/abs/")[-1])
            out[aid] = " ".join(e.find("a:summary", NS).text.split())
        time.sleep(3.1)
    return out


def fetch_fulltext(aid: str) -> str:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    pdf = PDF_DIR / (aid.replace("/", "_") + ".pdf")
    if not pdf.exists() or pdf.stat().st_size < 10_000:
        r = requests.get(f"https://arxiv.org/pdf/{aid}", timeout=120,
                         headers={"User-Agent": "findpaper-research (academic evaluation)"})
        time.sleep(2.0)
        if r.status_code != 200 or not r.content.startswith(b"%PDF"):
            return ""
        pdf.write_bytes(r.content)
    txt = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, text=True).stdout
    txt = re.sub(r"-\n(?=[a-z])", "", txt)
    txt = " ".join(txt.split())
    # drop the bibliography: cut at the last References/Bibliography heading in the final 40% of the text
    cut = [m.start() for m in re.finditer(r"\b(References|REFERENCES|Bibliography|BIBLIOGRAPHY)\b", txt)]
    cut = [c for c in cut if c > 0.6 * len(txt)]
    return txt[: cut[-1]] if cut else txt


# ------------------------------------------------------------------ evidence selection
def passages(text: str) -> list[str]:
    w = text.split()
    return [" ".join(w[i:i + PASSAGE_WORDS]) for i in range(0, max(len(w) - PASSAGE_WORDS // 2, 1), STRIDE)]


def bm25_top(query: str, docs: list[list[str]], k: int, k1: float = 1.5, b: float = 0.75) -> list[int]:
    q = set(toks(query))
    n = len(docs)
    avg = sum(map(len, docs)) / max(n, 1)
    df = Counter(t for d in docs for t in set(d) if t in q)
    scores = []
    for i, d in enumerate(docs):
        tf = Counter(t for t in d if t in q)
        s = sum(math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5)) * tf[t] * (k1 + 1)
                / (tf[t] + k1 * (1 - b + b * len(d) / avg)) for t in tf)
        scores.append((s, i))
    return [i for s, i in sorted(scores, reverse=True)[:k] if s > 0]


def select_evidence(text: str, criteria: list[dict]) -> list[str]:
    ps = passages(text) if text else []
    if not ps:
        return []
    docs = [toks(p) for p in ps]
    chosen = []
    for c in criteria:
        for i in bm25_top(c["text"], docs, PER_CRITERION):
            if i not in chosen:
                chosen.append(i)
    return [ps[i] for i in sorted(chosen[:MAX_PASSAGES])]  # paper order, like Asta's snippet ordering


# ------------------------------------------------------------------ build
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True, help="where to write the answer key (keep outside judges' reach)")
    ap.add_argument("--seed", type=int, default=20261123)
    ap.add_argument("--evidence", choices=["bm25", "whole"], default="bm25",
                    help="bm25: per-criterion top passages; whole: the paper text itself (<= --max-words)")
    ap.add_argument("--max-words", type=int, default=15000)
    ap.add_argument("--cal", default="judge_calibration.jsonl", help="calibration file under data/")
    ap.add_argument("--out-dir", default="calibration", help="directory under judging/")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    out_dir = ROOT / "judging" / args.out_dir

    cal = read_jsonl(ROOT / "data" / args.cal)
    src = {r["id"]: r for name in ("complit_standard", "complit_implicit", "complit_unmet")
           for r in read_jsonl(ROOT / "data" / "sources" / f"{name}.jsonl")}
    ids = sorted({c["paper"]["arxiv"] for c in cal})
    abstracts = fetch_abstracts(ids)
    texts = {}
    for n, aid in enumerate(ids, 1):
        texts[aid] = fetch_fulltext(aid)
        if n % 20 == 0:
            print(f"  fulltext {n}/{len(ids)}")

    def paper_block(cid: str) -> dict:
        r = src[cid.split("-", 2)[2]]["paper"]
        return {"title": r["title"],
                "authors": "; ".join(f"{a['name']} ({a.get('affiliation') or 'n/a'})" for a in r["authors"]),
                "venue": r.get("venue") or "arXiv", "year": r.get("year"), "arxiv": r["arxiv_id"]}

    specs = []  # (cal item providing query+criteria, cal item providing paper, label)
    pos = [c for c in cal if c["label"] == "positive"]
    specs += [(c, c, c["label"]) for c in cal]
    pairs = set()
    while len(pairs) < N_RANDOM_NEG:  # distinct (query, paper) pairs, otherwise item ids collide
        a, b = rng.sample(range(len(pos)), 2)
        if pos[a]["paper"]["arxiv"] != pos[b]["paper"]["arxiv"]:  # same target paper would be a positive
            pairs.add((a, b))
    specs += [(pos[a], pos[b], "random_negative") for a, b in sorted(pairs)]

    blind, key = [], {}
    for qsrc, psrc, label in specs:
        crit = [c for c in qsrc["criteria"] if c["kind"] != "comparative"]
        rng.shuffle(crit)
        mapping = {f"c{i}": c["id"] for i, c in enumerate(crit, 1)}
        shown = [{"id": f"c{i}", "text": c["text"]} for i, c in enumerate(crit, 1)]
        aid = psrc["paper"]["arxiv"]
        item_id = hashlib.sha1(f"{args.seed}|{qsrc['cid']}|{psrc['cid']}|{label}".encode()).hexdigest()[:12]
        if args.evidence == "whole":
            w = texts[aid].split()[: args.max_words]
            evidence = [" ".join(w[i:i + PASSAGE_WORDS]) for i in range(0, len(w), PASSAGE_WORDS)]
        else:
            evidence = select_evidence(texts[aid], shown)
        blind.append({"item_id": item_id, "query": qsrc["query"], "criteria": shown, "paper": paper_block(psrc["cid"]),
                      "abstract": abstracts.get(aid, ""), "passages": evidence})
        key[item_id] = {"label": label, "query_from": qsrc["cid"], "paper_from": psrc["cid"],
                        "criteria": {sid: {"orig": oid, "kind": next(c["kind"] for c in crit if c["id"] == oid),
                                           "injected": next(c.get("injected", False) for c in crit if c["id"] == oid)}
                                     for sid, oid in mapping.items()},
                        "has_fulltext": bool(texts[aid])}
    rng.shuffle(blind)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / ("blind_items.jsonl" if args.evidence == "bm25" else f"blind_items_{args.evidence}.jsonl")
    with open(out_file, "w") as f:
        for b in blind:
            f.write(json.dumps(b, ensure_ascii=False) + "\n")
    Path(args.key).write_text(json.dumps(key, indent=1))
    print(len(blind), "blind items ->", out_file, "| key ->", args.key)
    print("labels:", Counter(v["label"] for v in key.values()))
    print("missing fulltext:", sorted(a for a, t in texts.items() if not t), "| missing abstract:",
          sorted(a for a in ids if a not in abstracts))
    print("passages/item:", sorted(Counter(len(b["passages"]) for b in blind).items()))


if __name__ == "__main__":
    main()
