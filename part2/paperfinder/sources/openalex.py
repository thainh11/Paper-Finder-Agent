"""OpenAlex works API. Costs (x-ratelimit headers, 2026-11): keyword search and search.semantic
10 credits, list+filter 1 credit, singleton 0; 10k credits/day per key. All GETs are cached."""
from __future__ import annotations

import asyncio
import re
import time
from urllib.parse import urlencode

import httpx

from ..cache import KVCache, key_of
from ..config import SETTINGS
from ..meter import meter
from ..models import Paper

BASE = "https://api.openalex.org"
SELECT = ("id,display_name,publication_year,doi,ids,cited_by_count,type,abstract_inverted_index,"
          "authorships,primary_location,locations,referenced_works")
SKIP_TYPES = {"paratext", "peer-review", "supplementary-materials", "erratum", "retraction", "editorial", "grant"}


class OutOfBudget(RuntimeError):
    pass


_cache = KVCache(SETTINGS.cache_dir / "openalex.sqlite")
_client: httpx.AsyncClient | None = None
_remaining: int | None = None
_locks = {"semantic": asyncio.Lock(), "other": asyncio.Lock()}
_last = {"semantic": 0.0, "other": 0.0}
_MIN_GAP = {"semantic": 1.05, "other": 0.11}  # semantic endpoint is limited to 1 req/s


def _http() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=60)
    return _client


async def _get(path: str, params: dict, *, cost: int) -> dict:
    global _remaining
    params = {k: v for k, v in params.items() if v is not None}
    k = key_of(path, sorted(params.items()))
    m = meter()
    if (hit := _cache.get(k)) is not None:
        m.openalex_cached += 1
        m.openalex_credits += cost  # nominal price, so cached reruns report the cost of a fresh run
        return hit
    if cost and _remaining is not None and _remaining - cost < SETTINGS.openalex_reserve:
        raise OutOfBudget(f"OpenAlex credits remaining {_remaining}")
    kind = "semantic" if "search.semantic" in params else "other"
    url = f"{BASE}/{path}?{urlencode({**params, 'api_key': SETTINGS.openalex_api_key})}"
    for attempt in range(6):
        async with _locks[kind]:
            wait = _last[kind] + _MIN_GAP[kind] - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            _last[kind] = time.monotonic()
        r = await _http().get(url)
        if r.status_code == 429 or r.status_code >= 500:
            await asyncio.sleep(2 * (attempt + 1))
            continue
        if "x-ratelimit-remaining" in r.headers:
            _remaining = int(r.headers["x-ratelimit-remaining"])
        if r.status_code == 404:
            data: dict = {}
        else:
            r.raise_for_status()
            data = r.json()
        m.openalex_calls += 1
        m.openalex_credits += int(r.headers.get("x-ratelimit-credits-used", cost))
        _cache.set(k, data)
        return data
    raise RuntimeError(f"OpenAlex failed: {path} {params}")


def remaining_credits() -> int | None:
    return _remaining


def _abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = sorted((i, w) for w, idx in inv.items() for i in idx)
    return " ".join(w for _, w in pos)


def _arxiv_id(w: dict) -> str | None:
    for loc in w.get("locations") or []:
        m = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}|[a-z\-]+/[0-9]{7})", loc.get("landing_page_url") or "")
        if m:
            return m.group(1)
    doi = (w.get("doi") or "").lower()
    m = re.search(r"10\.48550/arxiv\.(.+)$", doi)
    return m.group(1) if m else None


def to_paper(w: dict) -> Paper | None:
    if not w or not w.get("display_name") or w.get("type") in SKIP_TYPES:
        return None
    wid = w["id"].rsplit("/", 1)[-1]
    doi = (w.get("doi") or "").lower().replace("https://doi.org/", "") or None
    src = ((w.get("primary_location") or {}).get("source") or {})
    return Paper(
        key=wid, title=w["display_name"], abstract=_abstract(w.get("abstract_inverted_index")),
        year=w.get("publication_year"), venue=src.get("display_name") or "",
        authors=[a["author"]["display_name"] for a in (w.get("authorships") or [])[:8] if a.get("author")],
        cited_by=w.get("cited_by_count") or 0, doi=doi, arxiv=_arxiv_id(w), openalex=wid,
        refs=[r.rsplit("/", 1)[-1] for r in w.get("referenced_works") or []],
        url=w.get("doi") or w["id"])


def _filters(year_min: int | None = None, year_max: int | None = None, extra: str | None = None) -> str | None:
    parts = [extra] if extra else []
    if year_min:
        parts.append(f"from_publication_date:{year_min}-01-01")
    if year_max:
        parts.append(f"to_publication_date:{year_max}-12-31")
    return ",".join(parts) or None


def _papers(data: dict) -> list[Paper]:
    return [p for w in data.get("results") or [] if (p := to_paper(w))]


async def keyword_search(q: str, n: int = 50, **yr) -> list[Paper]:
    return _papers(await _get("works", {"search": q, "per_page": n, "select": SELECT, "filter": _filters(**yr)}, cost=10))


def _year_filter(year_min: int | None = None, year_max: int | None = None) -> str | None:
    """search.semantic rejects from/to_publication_date with HTTP 400; it accepts publication_year (EVAL_LOG E4)."""
    if year_min and year_max:
        return f"publication_year:{year_min}-{year_max}"
    if year_min:
        return f"publication_year:>{year_min - 1}"
    if year_max:
        return f"publication_year:<{year_max + 1}"
    return None


async def semantic_search(q: str, n: int = 50, **yr) -> list[Paper]:
    return _papers(await _get("works", {"search.semantic": q[:1000], "per_page": min(n, 50), "select": SELECT,
                                        "filter": _year_filter(**yr)}, cost=10))


async def title_search(title: str, n: int = 10) -> list[Paper]:
    return _papers(await _get("works", {"filter": f"title.search:{title[:300].replace(',', ' ')}", "per_page": n,
                                        "select": SELECT}, cost=10))


async def citing(wid: str, n: int = 100, **yr) -> list[Paper]:
    """Forward snowball: papers that cite `wid`, most cited first."""
    return _papers(await _get("works", {"filter": _filters(extra=f"cites:{wid}", **yr), "per_page": n,
                                        "sort": "cited_by_count:desc", "select": SELECT}, cost=1))


async def works_by_ids(wids: list[str]) -> list[Paper]:
    """Batch lookup (backward snowball): 50 ids per 1-credit call."""
    chunks = [wids[i : i + 50] for i in range(0, len(wids), 50)]
    datas = await asyncio.gather(*(_get("works", {"filter": "openalex_id:" + "|".join(c), "per_page": 50,
                                                   "select": SELECT}, cost=1) for c in chunks))
    return [p for d in datas for p in _papers(d)]


async def by_doi(doi: str) -> Paper | None:
    return to_paper(await _get(f"works/doi:{doi}", {"select": SELECT}, cost=0))
