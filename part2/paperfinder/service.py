"""HTTP service.
  POST /api/search            {"query": str, "mode": "fast"|"diligent"} -> full result JSON
  GET  /api/search/stream?query=..&mode=..  -> Server-Sent Events: one `step` event per trace step, then `result`
  GET  /                      -> demo page (static/index.html; style.css, app.js and fonts under /static/)
Run: uvicorn paperfinder.service:app --port 8300"""
from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from .agent import MODES, find_papers

app = FastAPI(title="paperfinder")
STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class SearchRequest(BaseModel):
    query: str
    mode: str = "fast"
    verify: bool = True


def _check(query: str, mode: str) -> None:
    if not query.strip():
        raise HTTPException(400, "empty query")
    if mode not in MODES:
        raise HTTPException(400, f"mode must be one of {list(MODES)}")


@app.post("/api/search")
async def search(req: SearchRequest) -> dict:
    _check(req.query, req.mode)
    return asdict(await find_papers(req.query, req.mode, verify=req.verify))


@app.get("/api/search/stream")
async def search_stream(query: str, mode: str = "fast", verify: bool = True) -> EventSourceResponse:
    _check(query, mode)
    q: asyncio.Queue = asyncio.Queue()

    async def run() -> None:
        try:
            res = await find_papers(query, mode, emit=q.put, verify=verify)
            await q.put({"step": "_result", "result": asdict(res)})
        except Exception as e:  # surfaced to the client as an error event
            await q.put({"step": "_error", "error": f"{type(e).__name__}: {e}"})

    task = asyncio.create_task(run())

    async def events():
        try:
            while True:
                ev = await q.get()
                if ev["step"] == "_result":
                    yield {"event": "result", "data": json.dumps(ev["result"], ensure_ascii=False)}
                    return
                if ev["step"] == "_error":
                    yield {"event": "error", "data": ev["error"]}
                    return
                yield {"event": "step", "data": json.dumps(ev, ensure_ascii=False)}
        finally:
            task.cancel()

    return EventSourceResponse(events())


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")
