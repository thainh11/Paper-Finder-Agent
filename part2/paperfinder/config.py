"""Runtime settings. Every external endpoint is configurable through environment variables
(or a KEY=VALUE `.env` next to part2/ or its parent) so the agent runs on any OpenAI-compatible LLM."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_env_files() -> None:
    # Values may contain spaces and are not shell-quoted, so parse instead of `source`.
    for p in (ROOT / ".env", ROOT.parent / ".env"):
        if not p.exists():
            continue
        for line in p.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env_files()


def _env(key: str, default: str) -> str:
    return os.environ.get(key, default)


@dataclass(frozen=True)
class Settings:
    llm_base_url: str = _env("PF_LLM_BASE_URL", "http://localhost:8115/v1")
    llm_model: str = _env("PF_LLM_MODEL", "swift15-qwen38-27b")
    llm_api_key: str = _env("PF_LLM_API_KEY", "EMPTY")
    llm_concurrency: int = int(_env("PF_LLM_CONCURRENCY", "16"))
    emb_base_url: str = _env("PF_EMB_BASE_URL", "http://localhost:8121/v1")
    emb_model: str = _env("PF_EMB_MODEL", "Qwen3-Embedding-4B")
    openalex_api_key: str = _env("OPENALEX_API_KEY", "")
    openalex_reserve: int = int(_env("PF_OPENALEX_RESERVE", "200"))
    cache_dir: Path = Path(_env("PF_CACHE_DIR", str(ROOT / "cache")))
    # Date shown to the query analyzer ("Today is ..."); empty = the current local date. Part of the LLM cache key,
    # so pin it (YYYY-MM-DD) to replay runs made on another day from cache.
    today: str = _env("PF_TODAY", "")


SETTINGS = Settings()
