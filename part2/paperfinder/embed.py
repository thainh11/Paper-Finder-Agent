"""Embeddings through an OpenAI-compatible /v1/embeddings endpoint (default Qwen3-Embedding-4B).
Qwen3-Embedding expects an instruction prefix on queries only; documents are embedded raw.
Cached vectors are stored as base64 float16 to keep the cache small."""
from __future__ import annotations

import asyncio
import base64

import numpy as np
from openai import AsyncOpenAI

from .cache import KVCache, key_of
from .config import SETTINGS
from .meter import meter

_client = AsyncOpenAI(base_url=SETTINGS.emb_base_url, api_key="EMPTY", timeout=120, max_retries=3)
_cache = KVCache(SETTINGS.cache_dir / "emb.sqlite")
_sem = asyncio.Semaphore(4)
QUERY_INSTRUCT = ("Instruct: Given a description of the scientific papers a researcher is looking for, "
                  "retrieve paper titles and abstracts that match it\nQuery: ")
MAX_CHARS = 4000


async def _embed_batch(texts: list[str]) -> list[list[float]]:
    async with _sem:
        resp = await _client.embeddings.create(model=SETTINGS.emb_model, input=texts)
    return [d.embedding for d in resp.data]


def _decode(s: str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(s), dtype=np.float16).astype(np.float32)


async def embed(texts: list[str], *, is_query: bool = False) -> np.ndarray:
    """L2-normalised matrix (len(texts), dim)."""
    if not texts:
        return np.zeros((0, 1), dtype=np.float32)
    texts = [((QUERY_INSTRUCT if is_query else "") + t)[:MAX_CHARS] for t in texts]
    keys = [key_of(SETTINGS.emb_model, t) for t in texts]
    vecs: list[np.ndarray | None] = [None if (c := _cache.get(k)) is None else _decode(c) for k in keys]
    todo = [i for i, v in enumerate(vecs) if v is None]
    meter().emb_texts += len(todo)
    batches = [todo[i : i + 32] for i in range(0, len(todo), 32)]
    results = await asyncio.gather(*(_embed_batch([texts[i] for i in b]) for b in batches))
    for b, res in zip(batches, results):
        for i, v in zip(b, res):
            vecs[i] = np.asarray(v, dtype=np.float32)
            _cache.set(keys[i], base64.b64encode(vecs[i].astype(np.float16).tobytes()).decode())
    mat = np.stack(vecs).astype(np.float32)
    return mat / np.maximum(np.linalg.norm(mat, axis=1, keepdims=True), 1e-9)
