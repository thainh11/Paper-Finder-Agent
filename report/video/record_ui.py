"""Record the real paperfinder UI with Playwright (video + event times).

Needs the service on :8300 (PF_TODAY=2026-11-30). Writes build/rec/<name>.webm and
build/rec/<name>.json (event times in seconds from the start of the recording).

  live     a fresh Fast + full-text-check search on a new query (real LLM and OpenAlex calls)
  abstain  the CompLit unmet-0151 request, answered from the response cache
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path("/raid/hayden_all/findpaper")
REC = ROOT / "report/video/build/rec"
URL = "http://127.0.0.1:8300/"
SIZE = {"width": 1600, "height": 1000}

Q_LIVE = (
    "Methods for LLM-based literature search agents that judge each candidate paper against "
    "explicit criteria, and that are evaluated on a public paper-search benchmark."
)
Q_ABSTAIN = json.loads(
    (ROOT / "part2/eval/runs/complit-setting_unmet-fast+verify2/unmet-0151.json").read_text()
)["query"]


class Rec:
    def __init__(self, browser, name: str):
        REC.mkdir(parents=True, exist_ok=True)
        self.name = name
        self.tmp = REC / f"_{name}"
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.ctx = browser.new_context(
            viewport=SIZE, record_video_dir=str(self.tmp), record_video_size=SIZE, device_scale_factor=1
        )
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(30000)
        self.t0 = time.monotonic()
        self.ev: dict[str, float] = {}

    def mark(self, key: str) -> None:
        self.ev[key] = round(time.monotonic() - self.t0, 2)
        print(self.name, key, self.ev[key], flush=True)

    def smooth_to(self, selector: str, block: str = "start", ms: int = 900) -> None:
        y = self.page.evaluate(
            f"""() => {{ const r = document.querySelector({selector!r}).getBoundingClientRect();
            const h = window.innerHeight;
            return window.scrollY + r.top - ({0 if block == "start" else "h/2 - r.height/2"}); }}"""
        )
        self.scroll_y(y, ms)

    def scroll_y(self, y: float, ms: int) -> None:
        cur = self.page.evaluate("window.scrollY")
        steps = max(1, ms // 30)
        for i in range(1, steps + 1):
            t = i / steps
            t = t * t * (3 - 2 * t)  # smoothstep
            self.page.evaluate(f"window.scrollTo(0, {cur + (y - cur) * t})")
            self.page.wait_for_timeout(30)

    def finish(self) -> None:
        video = self.page.video
        self.ctx.close()
        dest = REC / f"{self.name}.webm"
        shutil.move(video.path(), dest)
        shutil.rmtree(self.tmp, ignore_errors=True)
        (REC / f"{self.name}.json").write_text(json.dumps(self.ev, indent=2))
        print("saved", dest, flush=True)


def stage_states(page) -> dict[str, str]:
    return page.evaluate(
        """() => Object.fromEntries([...document.querySelectorAll('.step')].map(el =>
            [el.querySelector('.step__name').textContent, el.className]))"""
    )


def record_live(browser) -> None:
    r = Rec(browser, "live")
    p = r.page
    p.goto(URL, wait_until="networkidle")
    p.wait_for_timeout(800)
    r.mark("loaded")
    p.click("#q")
    p.keyboard.type(Q_LIVE, delay=24)
    p.wait_for_timeout(1200)
    assert p.is_checked('input[name="mode"][value="fast"]') and p.is_checked("#verify")
    r.mark("click")
    p.click("#go")
    p.locator("#progress").wait_for(state="visible")
    p.wait_for_timeout(600)
    r.smooth_to("#progress", "start", 900)
    deadline = time.time() + 600
    seen: set[str] = set()
    while time.time() < deadline:
        if p.locator("#error .error").count():
            raise RuntimeError(p.locator("#error").inner_text()[:400])
        for name, cls in stage_states(p).items():
            if "step--running" in cls and name not in seen:
                seen.add(name)
                r.mark(f"stage_{name}")
        if p.locator("#results-wrap").is_visible() and p.locator("#go").is_enabled():
            break
        p.wait_for_timeout(250)
    else:
        raise TimeoutError("live search")
    p.wait_for_timeout(600)
    r.mark("done")
    p.wait_for_timeout(1200)
    # Results: the verified paper first, then its criteria with quotes.
    r.smooth_to("#answer-wrap", "start", 1000)
    p.wait_for_timeout(1500)
    r.mark("results")
    r.smooth_to("li.paper", "start", 1200)
    p.wait_for_timeout(2500)
    r.scroll_y(p.evaluate("window.scrollY") + 420, 3500)
    p.wait_for_timeout(2500)
    r.scroll_y(p.evaluate("window.scrollY") + 420, 3500)
    p.wait_for_timeout(2500)
    r.mark("end")
    print(
        "summary:", p.locator("#summary-line").inner_text(),
        "| heading:", p.locator("#answer h2").inner_text() if p.locator("#answer h2").count() else "-",
        flush=True,
    )
    r.finish()


def record_abstain(browser) -> None:
    r = Rec(browser, "abstain")
    p = r.page
    p.goto(URL, wait_until="networkidle")
    p.wait_for_timeout(800)
    r.mark("loaded")
    p.fill("#q", Q_ABSTAIN)
    p.wait_for_timeout(300)
    p.evaluate("document.querySelector('#q').scrollTop = 0")
    assert p.is_checked('input[name="mode"][value="fast"]') and p.is_checked("#verify")
    p.wait_for_timeout(6200)
    r.mark("click")
    p.click("#go")
    p.locator("#answer h2").wait_for(timeout=120000)
    p.wait_for_timeout(500)
    r.mark("answer")
    r.smooth_to("#answer", "start", 1000)
    p.wait_for_timeout(22000)
    r.scroll_y(p.evaluate("window.scrollY") + 380, 4500)
    p.wait_for_timeout(6000)
    r.mark("end")
    print("summary:", p.locator("#summary-line").inner_text(), "| heading:", p.locator("#answer h2").inner_text(), flush=True)
    r.finish()


def main() -> None:
    which = sys.argv[1:] or ["live", "abstain"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        )
        if "live" in which:
            record_live(browser)
        if "abstain" in which:
            record_abstain(browser)
        browser.close()


if __name__ == "__main__":
    main()
