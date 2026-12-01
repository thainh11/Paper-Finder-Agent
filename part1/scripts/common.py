"""Shared helpers for the Part 1 pipeline: paths, .env, query loading, scoring classes,
append-only disk cache, OpenAlex client with credit accounting.

PART1_ROOT overrides the project root (used by selftest.py to work in a temp copy).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from difflib import SequenceMatcher
from pathlib import Path

import requests

ROOT = Path(os.environ.get("PART1_ROOT", Path(__file__).resolve().parents[1]))
DATA = ROOT / "data"
RUNS = ROOT / "runs"
CACHE = ROOT / "cache"


def load_env() -> None:
    """Read KEY=VALUE lines from findpaper/.env (next to part1/) without overriding the environment."""
    for p in {Path(__file__).resolve().parents[2] / ".env", ROOT / ".env", ROOT.parent / ".env"}:
        if p.exists():
            for line in p.read_text().splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()


# ------------------------------------------------------------------ text
def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def title_sim(a: str, b: str) -> float:
    return SequenceMatcher(None, norm_title(a), norm_title(b)).ratio()


def sha(*parts: str, n: int = 12) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:n]


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()]


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False))
    tmp.replace(p)


# ------------------------------------------------------------------ queries and classes
def load_queries() -> dict[str, dict]:
    return {q["qid"]: q for q in read_jsonl(DATA / "queries.jsonl")}


def scoring_class(q: dict) -> str:
    """PROTOCOL.md §8: known_item (15) | metadata_set (4) | set_finding (35) | abstain (6)."""
    cat, sub = q["category"], q["subtype"]
    if cat == "UNMET":
        return "abstain"
    if cat == "NAV" or (cat == "HARD" and sub in ("implicit", "multi_nav")):
        return "known_item"
    if cat == "META" and sub == "meta_exact":
        return "metadata_set"
    return "set_finding"


JUDGED_CLASSES = ("set_finding", "abstain")


def load_runs(round_: str | int | None = None) -> list[dict]:
    """All runs/<run_id>.json with status != blocked (optionally one round); run_id round from run_sheet."""
    sheet = {}
    sp = DATA / "run_sheet.csv"
    if sp.exists():
        import csv
        sheet = {r["run_id"]: r for r in csv.DictReader(open(sp))}
    out = []
    for p in sorted(RUNS.glob("*.json")):
        r = json.loads(p.read_text())
        if "run_id" not in r:  # runs/session.json and other non-run files
            continue
        meta = sheet.get(r["run_id"], {})
        r.setdefault("round", meta.get("round", ""))
        r.setdefault("qid", meta.get("qid", ""))
        r.setdefault("probe_id", meta.get("probe_id", ""))
        if round_ is None or str(r["round"]) == str(round_):
            out.append(r)
    return out


# ------------------------------------------------------------------ cache
class DiskCache:
    """Append-only JSONL key/value cache: every set() is on disk before it returns."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.d: dict = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self.d[rec["k"]] = rec["v"]

    def get(self, k, default=None):
        return self.d.get(k, default)

    def __contains__(self, k):
        return k in self.d

    def set(self, k, v) -> None:
        self.d[k] = v
        with open(self.path, "a") as f:
            f.write(json.dumps({"k": k, "v": v}, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ OpenAlex
OA = "https://api.openalex.org"
WORK_FIELDS = "id,display_name,publication_year,publication_date,doi,ids,cited_by_count,type"


class OpenAlex:
    """Thin client. Tracks remaining credits from response headers and refuses to spend below `reserve`."""

    def __init__(self, reserve: int = 300, pause: float = 0.11):
        self.key = os.environ.get("OPENALEX_API_KEY")
        self.remaining: int | None = None
        self.reserve, self.pause = reserve, pause
        self.spent = 0

    class OutOfBudget(RuntimeError):
        pass

    def get(self, path: str, cost: int = 10, **params) -> dict | None:
        """cost = expected credits (10 for any search filter, 1 for list+filter, 0 for singleton)."""
        if self.remaining is not None and cost and self.remaining - cost < self.reserve:
            raise self.OutOfBudget(f"OpenAlex credits low ({self.remaining}); rerun after the daily reset")
        if self.key:
            params["api_key"] = self.key
        for attempt in range(5):
            time.sleep(self.pause)
            r = requests.get(f"{OA}/{path}", params=params, timeout=60)
            if "x-ratelimit-remaining" in r.headers:
                self.remaining = int(r.headers["x-ratelimit-remaining"])
            if r.status_code == 200:
                self.spent += cost
                return r.json()
            if r.status_code == 404:
                return None
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 * (attempt + 1))
                continue
            r.raise_for_status()
        raise RuntimeError(f"OpenAlex failed after retries: {path}")


def work_record(w: dict) -> dict:
    ids = w.get("ids") or {}
    arx = ids.get("arxiv") or ""
    return {"w": w["id"].rsplit("/", 1)[-1], "title": w["display_name"], "year": w.get("publication_year"),
            "doi": (w.get("doi") or "").replace("https://doi.org/", "").lower() or None,
            "arxiv": arx.rsplit("/abs/", 1)[-1] if arx else None, "cites": w.get("cited_by_count") or 0,
            "type": w.get("type")}
