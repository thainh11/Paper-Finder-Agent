"""arXiv API search (free; the API asks for >= 3 s between requests). Covers recent preprints
that OpenAlex has not indexed yet. Must use https: plain http returns an empty body."""
from __future__ import annotations

import asyncio
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlencode

import httpx

from ..cache import KVCache, key_of
from ..config import SETTINGS
from ..meter import meter
from ..models import Paper

API = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
_cache = KVCache(SETTINGS.cache_dir / "arxiv.sqlite")
_lock = asyncio.Lock()
_last = 0.0


def _query(q: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z0-9\-]+", q) if len(w) > 2][:12]
    return " AND ".join(f"all:{w}" for w in words)


def parse_feed(xml: str) -> list[Paper]:
    out = []
    for e in ET.fromstring(xml).findall("a:entry", NS):
        aid = re.sub(r"v\d+$", "", (e.findtext("a:id", "", NS)).rsplit("/abs/", 1)[-1])
        title = re.sub(r"\s+", " ", e.findtext("a:title", "", NS)).strip()
        if not aid or not title:
            continue
        doi = e.findtext("arxiv:doi", None, NS)
        out.append(Paper(
            key=f"arxiv:{aid}", title=title,
            abstract=re.sub(r"\s+", " ", e.findtext("a:summary", "", NS)).strip(),
            year=int(e.findtext("a:published", "0000", NS)[:4]) or None, venue="arXiv",
            authors=[a.findtext("a:name", "", NS) for a in e.findall("a:author", NS)][:8],
            doi=doi.lower() if doi else None, arxiv=aid, url=f"https://arxiv.org/abs/{aid}"))
    return out


async def search(q: str, n: int = 50) -> list[Paper]:
    global _last
    sq = _query(q)
    if not sq:
        return []
    params = {"search_query": sq, "start": 0, "max_results": n, "sortBy": "relevance"}
    k = key_of("arxiv", params)
    if (hit := _cache.get(k)) is not None:
        return parse_feed(hit)
    async with _lock:
        wait = _last + 3.1 - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.get(f"{API}?{urlencode(params)}")
        _last = time.monotonic()
    meter().arxiv_calls += 1
    r.raise_for_status()
    _cache.set(k, r.text)
    return parse_feed(r.text)
