"""Open-access full text for verification: arXiv PDF first, else OpenAlex best_oa_location.pdf_url.
PDF -> pdftotext -> de-hyphenate, collapse whitespace, cut the bibliography. Text is cached on disk.
Same extraction policy as the calibrated Part 1 judge (part1/scripts/fetch_evidence.py)."""
from __future__ import annotations

import asyncio
import re

import httpx

from .config import SETTINGS
from .sources import openalex as oa

TEXT_DIR = SETTINGS.cache_dir / "fulltext"
MIN_WORDS = 1500
UA = {"User-Agent": "paperfinder (academic research prototype)"}
_arxiv_lock = asyncio.Lock()
_sem = asyncio.Semaphore(4)


def clean(txt: str) -> str:
    txt = re.sub(r"-\n(?=[a-z])", "", txt)
    txt = " ".join(txt.split())
    cut = [m.start() for m in re.finditer(r"\b(References|REFERENCES|Bibliography|BIBLIOGRAPHY)\b", txt)]
    cut = [c for c in cut if c > 0.6 * len(txt)]
    return txt[: cut[-1]] if cut else txt


async def _pdf_text(url: str, is_arxiv: bool) -> str:
    async with httpx.AsyncClient(timeout=90, follow_redirects=True, headers=UA) as c:
        if is_arxiv:  # arXiv etiquette: one download at a time, paced
            async with _arxiv_lock:
                r = await c.get(url)
                await asyncio.sleep(1.0)
        else:
            r = await c.get(url)
    if r.status_code != 200 or not r.content.startswith(b"%PDF") or len(r.content) > 40_000_000:
        return ""
    proc = await asyncio.create_subprocess_exec("pdftotext", "-enc", "UTF-8", "-", "-", stdin=asyncio.subprocess.PIPE,
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    out, _ = await proc.communicate(r.content)
    return clean(out.decode("utf-8", "ignore"))


async def fetch(key: str, arxiv: str | None, openalex: str | None) -> str:
    """Full text ('' when no open-access PDF with >= MIN_WORDS words was found)."""
    path = TEXT_DIR / f"{re.sub(r'[^A-Za-z0-9._-]', '_', key)}.txt"
    if path.exists():
        return path.read_text()
    async with _sem:
        cands: list[tuple[str, bool]] = []
        if arxiv:
            cands.append((f"https://arxiv.org/pdf/{arxiv}", True))
        if openalex:
            w = await oa._get(f"works/{openalex}", {"select": "best_oa_location"}, cost=0)
            if pdf := ((w or {}).get("best_oa_location") or {}).get("pdf_url"):
                cands.append((pdf, False))
        txt = ""
        for url, is_arxiv in cands:
            try:
                txt = await _pdf_text(url, is_arxiv)
            except (httpx.HTTPError, OSError):
                txt = ""
            if len(txt.split()) >= MIN_WORDS:
                break
            txt = ""
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(txt)  # an empty file records "no full text" so it is not retried
    return txt


def words(text: str, n: int) -> str:
    return " ".join(text.split()[:n])

