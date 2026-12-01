"""Compute exact gold sets for the metadata queries (OWN-META-01..04) from OpenAlex.

Gold is defined as "what OpenAlex returns for the formal specification below" at computation
time; the specification and pinned entity IDs are stored with the gold so the set can be
recomputed. Known noise: OpenAlex author splitting, incomplete citation links, venue aliasing.
At normalization time the gold is cross-checked against Semantic Scholar (union, with conflicts listed).

Usage: OPENALEX_API_KEY=... python scripts/compute_meta_gold.py
(without a key the shared $0.10/day budget is enough: ~10 filter calls + 4 entity searches)
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "meta_gold.json"
API = "https://api.openalex.org"
SELECT = "id,doi,display_name,publication_year,primary_location,ids"


def get(path: str, **params) -> dict:
    if key := os.environ.get("OPENALEX_API_KEY"):
        params["api_key"] = key
    for k in range(5):
        r = requests.get(f"{API}/{path}", params=params, timeout=60)
        if r.status_code == 200:
            return r.json()
        time.sleep(2 * (k + 1))
    r.raise_for_status()
    return {}


def author_ids(name: str, institution_hint: str) -> list[str]:
    """All OpenAlex author records whose name matches exactly and whose affiliations mention the hint."""
    res = get("authors", search=name, per_page=25,
              select="id,display_name,works_count,affiliations,last_known_institutions")["results"]
    keep = []
    for a in res:
        if a["display_name"].lower() != name.lower():
            continue
        insts = [i["institution"]["display_name"] for i in a.get("affiliations") or []]
        insts += [i["display_name"] for i in a.get("last_known_institutions") or []]
        if any(institution_hint.lower() in i.lower() for i in insts):
            keep.append(a["id"].rsplit("/", 1)[-1])
    return keep


def works(filter_: str, exclude_titles: tuple[str, ...] = ()) -> list[dict]:
    """All works matching the filter, deduplicated by normalized title, minus documented exclusions."""
    out, cursor = [], "*"
    while cursor:
        page = get("works", filter=filter_, per_page=200, cursor=cursor, select=SELECT)
        out += page["results"]
        cursor = page["meta"].get("next_cursor")
        if not page["results"]:
            break
    seen, papers = set(), []
    for w in out:
        key = re.sub(r"[^a-z0-9]+", " ", w["display_name"].lower()).strip()
        if key in seen or any(key.startswith(x) for x in exclude_titles):
            continue
        seen.add(key)
        papers.append({
            "openalex": w["id"].rsplit("/", 1)[-1],
            "doi": w.get("doi"),
            "arxiv": (w.get("ids") or {}).get("arxiv"),
            "title": w["display_name"],
            "year": w["publication_year"],
            "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name"),
        })
    return papers


def main() -> None:
    spec = {}

    liang = author_ids("Percy Liang", "Stanford")
    hashimoto = author_ids("Tatsunori Hashimoto", "Stanford")
    spec["OWN-META-01"] = {
        "spec": "works with >=1 author record of Percy Liang AND >=1 of Tatsunori Hashimoto, publication_year=2023",
        "pinned": {"percy_liang": liang, "tatsunori_hashimoto": hashimoto},
        "filter": f"authorships.author.id:{'|'.join(liang)},authorships.author.id:{'|'.join(hashimoto)},publication_year:2023",
    }

    pasa, litsearch = "W4412945469", "W4404782900"  # resolved via /works/doi:10.48550/arXiv.2501.10120 and .2407.18940
    spec["OWN-META-02"] = {
        "spec": "works citing both PaSa (arXiv:2501.10120) and LitSearch (arXiv:2407.18940)",
        "pinned": {"pasa": pasa, "litsearch": litsearch},
        "filter": f"cites:{pasa},cites:{litsearch}",
    }

    # OpenAlex attaches one clinical paper by a homonymous author to this record; excluded explicitly.
    chen = author_ids("Danqi Chen", "Princeton")
    spec["OWN-META-03"] = {
        "spec": "works by Danqi Chen (Princeton author record), publication_year=2024, deduplicated by title",
        "pinned": {"danqi_chen": chen},
        "filter": f"authorships.author.id:{'|'.join(chen)},publication_year:2024",
        "excluded_misattributions": ["clinical value of metagenomic sequencing"],
    }

    nmi = get("sources", filter="issn:2522-5839", select="id,display_name")["results"]
    eth = get("institutions", filter="ror:https://ror.org/05a28rw58", select="id,display_name")["results"]
    nmi_id, eth_id = nmi[0]["id"].rsplit("/", 1)[-1], eth[0]["id"].rsplit("/", 1)[-1]
    spec["OWN-META-04"] = {
        "spec": "works in Nature Machine Intelligence (ISSN 2522-5839), publication_year=2025, >=1 author affiliated with ETH Zurich (ROR 05a28rw58); research articles only",
        "pinned": {"source": nmi_id, "institution": eth_id},
        "filter": f"primary_location.source.id:{nmi_id},publication_year:2025,authorships.institutions.lineage:{eth_id},type:article",
    }

    for qid, s in spec.items():
        s["papers"] = works(s["filter"], tuple(s.get("excluded_misattributions", ())))
        s["computed_at"] = time.strftime("%Y-%m-%d")
        print(qid, len(s["papers"]), s["pinned"])
    OUT.write_text(json.dumps(spec, indent=1, ensure_ascii=False))
    print("->", OUT)


if __name__ == "__main__":
    main()
