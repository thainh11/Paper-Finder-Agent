"""OpenAI-compatible chat model (LangChain ChatOpenAI) returning parsed JSON, with disk cache, concurrency cap
and retries. The cache key is the request itself (model, messages, max_tokens, temperature), independent of the
client library."""
from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from langchain_openai import ChatOpenAI
from openai import LengthFinishReasonError

from .cache import KVCache, key_of
from .config import SETTINGS
from .meter import meter

# vLLM-served Qwen3 models: disable the thinking block (it only adds latency here); JSON mode is set per call.
_EXTRA = {"chat_template_kwargs": {"enable_thinking": False}}
_llm = ChatOpenAI(model=SETTINGS.llm_model, base_url=SETTINGS.llm_base_url, api_key=SETTINGS.llm_api_key,
                  timeout=180, max_retries=2, extra_body=_EXTRA)
_sem = asyncio.Semaphore(SETTINGS.llm_concurrency)
_cache = KVCache(SETTINGS.cache_dir / "llm.sqlite")


class LLMError(RuntimeError):
    pass


def parse_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
        raise


async def chat_json(system: str, user: str, *, max_tokens: int = 1500, temperature: float = 0.0,
                    attempts: int = 3) -> dict[str, Any]:
    """One chat call whose reply must be a JSON object. Identical requests are served from cache;
    a cache hit still adds the original token usage to the meter so reported cost equals a fresh run."""
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    k = key_of(SETTINGS.llm_model, msgs, max_tokens, temperature)
    m = meter()
    if (hit := _cache.get(k)) is not None:
        m.llm_cached += 1
        m.prompt_tokens += hit["usage"][0]
        m.completion_tokens += hit["usage"][1]
        return hit["out"]
    last: Exception | None = None
    usage = [0, 0]
    for attempt in range(attempts):
        async with _sem:
            try:
                resp = await _llm.ainvoke(msgs, max_tokens=max_tokens,
                                          temperature=temperature if attempt == 0 else 0.3,
                                          response_format={"type": "json_object"})
            except LengthFinishReasonError as e:
                # ChatOpenAI raises on a reply cut at max_tokens, where the plain openai client returned the
                # truncated text; handle it like any unparsable reply (retry, then LLMError), as before E6.
                m.llm_calls += 1
                last = e
                continue
        m.llm_calls += 1
        if u := resp.usage_metadata:
            usage[0] += u["input_tokens"]
            usage[1] += u["output_tokens"]
            m.prompt_tokens += u["input_tokens"]
            m.completion_tokens += u["output_tokens"]
        try:
            out = parse_json(resp.text)
            if not isinstance(out, dict):
                raise ValueError("reply is not a JSON object")
            _cache.set(k, {"out": out, "usage": usage})
            return out
        except (ValueError, json.JSONDecodeError) as e:
            last = e
    raise LLMError(f"no valid JSON after {attempts} attempts: {last}")
