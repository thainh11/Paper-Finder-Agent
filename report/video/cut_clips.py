"""Turn the two Playwright recordings into captioned 1920x1080 clips for assemble.py.

Each recording becomes one composite clip: real-time stretches stay at 1x, the long waits are
sped up, and every piece carries a caption bar with the query. Piece lengths follow the
narration lengths in audio/durations.json. Writes build/clip_<name>.mp4 and build/clips.json
(start offset of every named piece), which assemble.py reads.
"""
from __future__ import annotations

import html
import json
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

from record_ui import Q_ABSTAIN, Q_LIVE

ROOT = Path("/raid/hayden_all/findpaper/report/video")
BUILD = ROOT / "build"
REC = BUILD / "rec"
FONT = Path("/raid/hayden_all/findpaper/part2/paperfinder/static/fonts/AtkinsonHyperlegible-normal-400.woff2")

# Verbatim excerpts of the CompLit unmet-0151 request, joined by ellipses.
ABSTAIN_SHOWN = (
    "I need the sought paper to show that round-to-nearest methods converge and maintain high "
    "accuracy across all batch sizes. … I'm specifically looking for work whose key finding "
    "differs from FP4 All the Way: Fully Quantized Training of LLMs …"
)
assert ABSTAIN_SHOWN.split(" … ")[0] in Q_ABSTAIN and "differs from FP4 All the Way: Fully Quantized Training of LLMs" in Q_ABSTAIN

# Frame fractions of the STORY entries in assemble.py (p2a: slide 0.48, UI 0.52).
P2A_UI = 0.52
HOLD_LIVE_B = 3.5  # silent hold between p2a and p2b
HOLD_LIVE_C = 1.0 + 0.4  # silent hold after p2b plus the gap that extends it
HOLD_ABS = 2.0
TAIL = 1.0  # spare footage after the last piece


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def render_bars(bars: dict[str, tuple[str, str]]) -> dict[str, Path]:
    sections = "".join(
        f'<section class="bar" id="{k}"><div class="cap">{html.escape(c)}</div>'
        f'<div class="qry"><b>Query:</b> “{html.escape(q)}”</div></section>'
        for k, (c, q) in bars.items()
    )
    page_html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: Atkinson; src: url("{FONT.as_uri()}") format("woff2"); }}
html, body {{ margin: 0; background: #111; }}
.bar {{ width: 1920px; height: 150px; background: #1E3A5F; color: #fff; padding: 8px 48px 0; box-sizing: border-box; overflow: hidden; }}
.cap {{ font: 400 28px/44px Atkinson, sans-serif; white-space: nowrap; }}
.qry {{ font: 400 22px/30px Atkinson, sans-serif; color: #CBD5E1; }}
.qry b {{ color: #fff; }}
</style></head><body>{sections}</body></html>"""
    path = BUILD / "bars.html"
    path.write_text(page_html)
    out = {}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True, args=["--no-sandbox", "--disable-gpu"])
        page = b.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(path.as_uri(), wait_until="networkidle")
        page.wait_for_timeout(200)
        for k in bars:
            out[k] = BUILD / f"bar_{k}.png"
            page.locator(f"#{k}").screenshot(path=str(out[k]))
        b.close()
    return out


def piece(src: Path, bar: Path, t0: float, t1: float, out: float, dest: Path) -> None:
    k = out / (t1 - t0)
    graph = (
        f"[0:v]trim=start={t0:.3f}:end={t1:.3f},setpts=(PTS-STARTPTS)*{k:.5f},fps=30,"
        "scale=1488:930:flags=lanczos,pad=1920:1080:216:0:color=0xF8FAFC[v];[v][1:v]overlay=0:930,format=yuv420p[o]"
    )
    run([
        "ffmpeg", "-y", "-i", str(src), "-i", str(bar), "-filter_complex", graph, "-map", "[o]",
        "-t", f"{out:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", "30", str(dest),
    ])


def compose(name: str, pieces: list[tuple[str, Path, float, float, float, str]]) -> dict[str, float]:
    """pieces: (label, source, t0, t1, out_seconds, bar_key). Returns start offset per label."""
    parts, starts, at = [], {}, 0.0
    for i, (label, src, t0, t1, out, bar) in enumerate(pieces):
        dest = BUILD / f"_{name}_{i}.mp4"
        piece(src, BARS[bar], t0, t1, out, dest)
        parts.append(dest)
        starts[label] = round(at, 3)
        at += out
        print(f"{name}.{label}: real {t0:.1f}-{t1:.1f}s -> {out:.2f}s (x{(t1 - t0) / out:.1f})", flush=True)
    lst = BUILD / f"_{name}.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    dest = BUILD / f"clip_{name}.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(dest)])
    print(name, "total", round(at, 2), "s", flush=True)
    return starts


BARS: dict[str, Path] = {}


def main() -> None:
    d = json.loads((ROOT / "audio/durations.json").read_text())
    live_ev = json.loads((REC / "live.json").read_text())
    abs_ev = json.loads((REC / "abstain.json").read_text())
    live_src, abs_src = REC / "live.webm", REC / "abstain.webm"

    ui_a = d["p2a"] * P2A_UI
    ev = live_ev
    t_search = ev["done"] - ev["click"]
    t_abs = abs_ev["answer"] - abs_ev["click"]

    # Pieces of the live clip: 1x typing, sped-up wait, sped-up full-text check, 1x results.
    la1_real = (max(0.0, ev["loaded"] - 0.4), ev["click"] + 1.4)
    la1_out = la1_real[1] - la1_real[0]
    la2_real = (ev["click"] + 1.4, ev["stage_Check criteria"])
    la2_out = ui_a - la1_out
    lb_real = (ev["stage_Check criteria"], ev["done"])
    lc_out = d["p2b"] + HOLD_LIVE_C + TAIL
    lc_real = (ev["results"], ev["results"] + lc_out)
    assert lc_real[1] <= ev["end"], "results recording too short"
    sp_a = (la2_real[1] - la2_real[0]) / la2_out
    sp_b = (lb_real[1] - lb_real[0]) / HOLD_LIVE_B

    # Pieces of the abstain clip: 1x form, sped-up wait, 1x answer.
    total_abs = d["p3a"] + HOLD_ABS
    aa1_real = (abs_ev["click"] - 6.5, abs_ev["click"])
    aa2_out = 10.0
    aa3_out = total_abs - 6.5 - aa2_out + TAIL
    aa3_real = (abs_ev["answer"], abs_ev["answer"] + aa3_out)
    assert aa1_real[0] >= 0 and aa3_real[1] <= abs_ev["end"], "abstain recording too short"
    sp_c = t_abs / aa2_out

    cap_live = "Recorded live on the running service. Fast mode, full-text check on."
    BARS.update(render_bars({
        "live_type": (cap_live, Q_LIVE),
        "live_wait": (f"Same live search. The wait is sped up {sp_a:.0f}×. The whole search took {t_search:.0f} s.", Q_LIVE),
        "live_check": (f"Reading the full text of the top 10 papers, sped up {sp_b:.0f}×.", Q_LIVE),
        "live_card": ("The channels that found it, and a quote copied from the paper for every verdict.", Q_LIVE),
        "abs_form": ("Recorded live: the unanswerable request from Part 1 (CompLit unmet-0151).", ABSTAIN_SHOWN),
        "abs_wait": (f"The wait is sped up {sp_c:.0f}×. The real search took {t_abs:.0f} s.", ABSTAIN_SHOWN),
        "abs_answer": ("No paper meets every criterion: the near-miss, the requirement it fails, the refuting quote.", ABSTAIN_SHOWN),
    }))

    starts = {
        "live": compose("live", [
            ("a", live_src, *la1_real, la1_out, "live_type"),
            ("a2", live_src, *la2_real, la2_out, "live_wait"),
            ("b", live_src, *lb_real, HOLD_LIVE_B, "live_check"),
            ("c", live_src, *lc_real, lc_out, "live_card"),
        ]),
        "abs": compose("abs", [
            ("a", abs_src, *aa1_real, 6.5, "abs_form"),
            ("a2", abs_src, abs_ev["click"], abs_ev["answer"], aa2_out, "abs_wait"),
            ("b", abs_src, *aa3_real, aa3_out, "abs_answer"),
        ]),
    }
    (BUILD / "clips.json").write_text(json.dumps(starts, indent=2))


if __name__ == "__main__":
    main()
