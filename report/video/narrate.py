"""English narration for the demo, one file per section of video_script.md."""
from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts

OUT = Path("/raid/hayden_all/findpaper/report/video/audio")
VOICE = "en-US-AndrewNeural"
RATE = "-17%"
PITCH = "-2Hz"

SECTIONS = {
    "intro": (
        "Researchers describe the papers they need in plain language, and Ai2's Asta Find Papers "
        "is built for exactly that. I studied how it works, compared it with Google Scholar and "
        "Scholar Labs, rebuilt it on open APIs, and added one thing it lacks: checking every "
        'requirement in the full text, and saying "none" with evidence when nothing qualifies.'
    ),
    "p1a": (
        "Find Papers is a fixed workflow with LLM decisions at set points. I confirmed it three "
        "ways: Ai2's papers, the released code, and the product's own trace. It splits a request "
        "into weighted criteria, judges each paper on each criterion from its abstract, and adds "
        "up the scores. Adding them is the key detail. Take a paper that is perfect on every other "
        'criterion but clearly fails one of weight 0.3. It still scores 0.7, and 0.7 counts as "highly relevant".'
    ),
    "p1b": (
        "I compared five systems on the same requests. I pooled their results and judged every "
        "paper blind against its full text, with a judge validated on 220 papers whose answers "
        "are known. On a numeric request, open models above 100 billion parameters, Scholar Labs "
        "returned 14 relevant papers out of 20. Asta returned 2, and 16 of its papers violate the "
        "size requirement. Its own summary named BLOOM as the only match, but BLOOM is not in its "
        "list. On a negation request, every AI system did well, and so did a plain keyword query "
        "in Scholar."
    ),
    "p1c": (
        'When no paper fits, Asta says so, but still lists the near-miss second. Labs lists it '
        "third, with no warning at all."
    ),
    "p2a": (
        "My agent, paperfinder, follows the same design, built as a LangGraph workflow. It runs "
        "on OpenAlex and arXiv, a local 27-billion-parameter model, and local embeddings, so it "
        "needs no paid keys. A fast query costs about 61 model calls and less than one cent of "
        "OpenAlex credit."
    ),
    "p2b": (
        "Every paper shows which search channels found it, and every verdict comes with a quote "
        "copied from the paper."
    ),
    "p2c": (
        "On 100 LitSearch questions, it puts the cited paper in the top 20 for 58 percent. "
        "Google Scholar's published Recall at 5 on this benchmark is about 20 percent against my 40, "
        "but the corpora and judges differ, so that is not a like-for-like comparison. "
        "Most misses are retrieval: 21 percent of gold papers are never found, and only 1 percent "
        "are found and then misjudged. My first version also copied Asta's weakness: on the numeric "
        "request, 18 of its top 20 papers violated the size requirement."
    ),
    "p3a": (
        "So the third part adds a verification step. It reads the open-access full text of the top "
        "10 papers, and every verdict must quote the paper. This is the unanswerable request from "
        "Part 1, run live, with the wait sped up. It wants a paper "
        "showing that round-to-nearest converges at every batch size. The agent does not hand over "
        "the near-miss. It says no paper meets every criterion, names the closest paper and the "
        "requirement it fails, and quotes the sentence that shows it."
    ),
    "p3b": (
        "I tested this on CompLit, a benchmark that mixes answerable requests with requests that "
        "have no answer. Answering the top paper every time gets 0 of 30 unanswerable cases right. "
        "With verification, it abstains correctly on 28 of 30 and still answers 14 of 32 answerable "
        "ones. This held on a second, fresh sample, and the difference is significant. A rule that "
        'answers only when the top paper is "perfectly relevant", the signal Asta shows, rarely '
        "answers at all: 2 of 32."
    ),
    "p3c": (
        "I also want to be honest about the limits. Two later fixes I made were not measurably "
        "better. Claims that live only in figures cannot be checked from text. And about a third "
        "of the papers had no open full text."
    ),
    "close": (
        "Everything is in the repository: the frozen comparison protocol, the agent, the "
        "evaluation, and a log of every change I made after looking at results. The main takeaway "
        "is that a paper finder should verify before it answers, and say clearly when nothing fits. "
        "Thank you."
    ),
}


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    durations = {}
    for name, text in SECTIONS.items():
        dest = OUT / f"{name}.mp3"
        await edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH).save(str(dest))
        raw = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(dest)],
            text=True,
        ).strip()
        durations[name] = round(float(raw), 3)
        print(f"{name:6} {durations[name]:6.1f}s  {len(text.split())} words", flush=True)
    (OUT / "durations.json").write_text(json.dumps(durations, indent=2))
    print("total", round(sum(durations.values()), 1), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
