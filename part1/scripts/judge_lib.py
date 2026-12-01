"""Rubric judge (PROTOCOL.md §6): frozen prompt, output schema, validation, resumable batch runner.

The LLM backend is injected: `complete(prompt, *, model, schema) -> handle` with `handle.wait()`
returning the parsed JSON. In the agent harness this is `completion`; with an API key, wrap the
provider SDK in the same signature. Nothing here knows any label.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path

PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "judge_rubric.md"
VERDICTS = ["satisfied", "partial", "not_satisfied", "unknown"]
SCHEMA = {
    "type": "object",
    "properties": {"criteria": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "string"},
                       "verdict": {"type": "string", "enum": VERDICTS},
                       "evidence": {"type": "string"}},
        "required": ["id", "verdict", "evidence"]}}},
    "required": ["criteria"],
}


def build_prompt(item: dict, condition: str) -> str:
    """condition: 'full' (abstract + full-text passages) or 'abstract' (abstract only)."""
    if condition not in ("full", "abstract"):
        raise ValueError(condition)
    p = item["paper"]
    criteria = "\n".join(f"- {c['id']} [{'must' if c.get('must', True) else 'optional'}]: {c['text']}"
                         for c in item["criteria"])
    snippets = ("\n" + "\n".join(f"[P{i}] {s}" for i, s in enumerate(item["passages"], 1))
                if condition == "full" and item["passages"] else "(none provided)")
    fields = {"query": item["query"], "criteria": criteria, "title": p["title"], "authors": p.get("authors") or "n/a",
              "venue": p.get("venue") or "n/a", "year": str(p.get("year") or "n/a"),
              "abstract": item.get("abstract") or "(none provided)", "snippets": snippets,
              "citing_snippets": item.get("citing_snippets") or "(none provided)"}
    text = PROMPT_PATH.read_text()
    for k, v in fields.items():
        text = text.replace("{" + k + "}", v)
    return text


def validate(item: dict, out: dict) -> dict:
    """Exactly one valid verdict per criterion id; returns {id: {verdict, evidence}}."""
    want = [c["id"] for c in item["criteria"]]
    got = {}
    for c in out.get("criteria", []):
        if c.get("id") in want and c.get("verdict") in VERDICTS and c["id"] not in got:
            got[c["id"]] = {"verdict": c["verdict"], "evidence": c.get("evidence", "")}
    missing = [w for w in want if w not in got]
    if missing:
        raise ValueError(f"missing/invalid verdicts for {missing}")
    return got


def run(items: list[dict], condition: str, complete: Callable, model: str, out_path: str | Path,
        chunk: int = 16, retries: int = 2) -> dict:
    """Judge every item not yet in out_path (JSONL, appended). Returns counts."""
    out_path = Path(out_path)
    done = set()
    if out_path.exists():
        done = {json.loads(l)["item_id"] for l in out_path.read_text().splitlines() if l.strip()}
    todo = [it for it in items if it["item_id"] not in done]
    stats = {"done_before": len(done), "ok": 0, "failed": []}
    for start in range(0, len(todo), chunk):
        batch = todo[start:start + chunk]
        pending = {it["item_id"]: (it, 0) for it in batch}
        while pending:
            handles = {iid: complete(build_prompt(it, condition), model=model, schema=SCHEMA)
                       for iid, (it, _) in pending.items()}
            nxt = {}
            for iid, h in handles.items():
                it, tries = pending[iid]
                try:
                    verdicts = validate(it, h.wait())
                except Exception as e:  # noqa: BLE001 - any backend/parse failure is retried, then recorded
                    if tries + 1 <= retries:
                        nxt[iid] = (it, tries + 1)
                    else:
                        stats["failed"].append({"item_id": iid, "error": str(e)[:200]})
                    continue
                with open(out_path, "a") as f:
                    f.write(json.dumps({"item_id": iid, "condition": condition, "model": model,
                                        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                        "verdicts": verdicts}, ensure_ascii=False) + "\n")
                stats["ok"] += 1
            pending = nxt
    return stats
