"""Render the 1920x1080 slides. Every number is from report/report.md."""
from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path("/raid/hayden_all/findpaper/report/video/frames")
HTML = Path("/raid/hayden_all/findpaper/report/video/slides.html")
FONTS = Path("/raid/hayden_all/findpaper/part2/paperfinder/static/fonts")
MONO = Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>slides</title>
<style>
@font-face { font-family: "Atkinson"; font-weight: 400; src: url("FONT_SANS") format("woff2"); }
@font-face { font-family: "Atkinson"; font-weight: 700; src: url("FONT_BOLD") format("woff2"); }
@font-face { font-family: "Crimson"; font-weight: 400; src: url("FONT_SERIF") format("woff2"); }
@font-face { font-family: "Crimson"; font-weight: 600; src: url("FONT_SERIF") format("woff2"); }
@font-face { font-family: "Mono"; font-weight: 400; src: url("FONT_MONO") format("truetype"); }
@font-face { font-family: "Mono"; font-weight: 700; src: url("FONT_MONO") format("truetype"); }
* { box-sizing: border-box; }
html, body { margin: 0; background: #111; }
.slide {
  width: 1920px; height: 1080px; background: #F8FAFC; color: #0F172A;
  padding: 56px 84px 48px 96px; display: flex; flex-direction: column;
  font: 400 28px/1.45 Atkinson, sans-serif; position: relative; overflow: hidden;
}
.slide::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 12px; background: #1E3A5F; }
.top { display: flex; justify-content: space-between; align-items: baseline; color: #475569; font-size: 20px; letter-spacing: .04em; }
.top b { color: #1E3A5F; font-weight: 700; }
h1 { font: 600 68px/1.08 Crimson, Georgia, serif; color: #1E3A5F; margin: 28px 0 0; letter-spacing: -0.01em; }
h1.small { font-size: 56px; }
.lede { margin: 18px 0 0; max-width: 1500px; font-size: 30px; color: #334155; }
.grow { flex: 1; display: flex; flex-direction: column; justify-content: center; }
.foot { color: #64748B; font-size: 18px; }
.columns { display: grid; grid-template-columns: 1fr 1fr; gap: 36px; align-items: start; }
.card { background: #fff; border: 1px solid #CBD5E1; border-radius: 12px; padding: 28px 32px; }
.card h2 { margin: 0 0 8px; font: 600 36px/1.15 Crimson, Georgia, serif; color: #1E3A5F; }
.card .banner { display: inline-block; margin: 8px 0 14px; padding: 6px 12px; border-radius: 6px; background: #E9EEF5; color: #1E3A5F; font-weight: 700; font-size: 22px; }
.card .banner.warn { background: #FEF3C7; color: #854D0E; }
.card .banner.bad { background: #FEE2E2; color: #991B1B; }
.card ol, .card ul { margin: 8px 0 0; padding-left: 28px; }
.card li { margin: 10px 0; font-size: 24px; }
.card li b { display: block; }
.card .src { color: #64748B; font-size: 18px; margin-top: 12px; }
.q { font: 400 30px/1.35 Crimson, Georgia, serif; color: #1E3A5F; margin: 22px 0 28px; }
table { width: 100%; border-collapse: collapse; background: #fff; border-radius: 12px; overflow: hidden; }
th { text-align: right; font-size: 18px; color: #475569; font-weight: 700; padding: 14px 16px; border-bottom: 2px solid #1E3A5F; }
th:first-child, td:first-child { text-align: left; }
td { padding: 16px; border-bottom: 1px solid #E2E8F0; text-align: right; font-variant-numeric: tabular-nums; font-size: 26px; }
tr.hi td { background: #FEF3C7; }
td.em { color: #9A4608; font-weight: 700; }
.note { margin-top: 18px; color: #334155; font-size: 24px; }
pre { margin: 0; font: 400 22px/1.5 Mono, monospace; background: #0F172A; color: #E2E8F0; border-radius: 12px; padding: 28px 32px; }
pre .hl { display: block; background: #FEF3C7; color: #0F172A; margin: 0 -32px; padding: 0 32px; font-weight: 700; }
.split { display: grid; grid-template-columns: 1.15fr .85fr; gap: 40px; align-items: center; }
.call { background: #fff; border: 1px solid #CBD5E1; border-left: 6px solid #B45309; border-radius: 12px; padding: 28px 32px; }
.call b { display: block; font-size: 30px; color: #1E3A5F; margin-bottom: 10px; }
.call p { margin: 8px 0; font-size: 26px; }
.flow { display: flex; align-items: stretch; gap: 12px; }
.node { flex: 1; background: #fff; border: 1px solid #CBD5E1; border-radius: 12px; padding: 18px 16px; }
.node.on { border-color: #1E3A5F; box-shadow: inset 0 0 0 1px #1E3A5F; }
.node b { display: block; color: #1E3A5F; font-size: 26px; }
.node span { display: block; margin-top: 8px; color: #334155; font-size: 20px; line-height: 1.35; }
.arrow { align-self: center; color: #1E3A5F; font-size: 32px; }
.subflow { margin-top: 22px; color: #334155; font-size: 24px; }
.quote { font: 400 32px/1.35 Crimson, Georgia, serif; color: #1E3A5F; margin: 0; }
.miss { margin-top: 22px; font-size: 26px; }
.tree { font: 400 32px/1.55 Mono, monospace; background: #fff; border: 1px solid #CBD5E1; border-radius: 12px; padding: 28px 36px; }
.tree b { color: #1E3A5F; }
.take { margin-top: 28px; font: 600 36px/1.25 Crimson, Georgia, serif; color: #1E3A5F; max-width: 1500px; }
.limits { display: grid; gap: 18px; }
.limits div { background: #fff; border: 1px solid #CBD5E1; border-radius: 12px; padding: 22px 28px; font-size: 30px; }
.limits b { color: #1E3A5F; }
</style>
</head>
<body>

<section class="slide" id="s01">
  <div class="top"><b>paperfinder</b><span>A five-minute demo</span></div>
  <div class="grow">
    <h1>Finding papers<br>like Asta</h1>
    <p class="lede">Researchers describe the papers they need in plain language. This project rebuilds that search on open APIs, then checks every requirement in the full text.</p>
  </div>
  <div class="foot">Observation, an open agent, and grounded abstention.</div>
</section>

<section class="slide" id="s02">
  <div class="top"><b>The same request</b><span>Saved product sessions</span></div>
  <p class="q">“Open-weight language models with more than 100 billion parameters whose pretraining data composition is publicly documented.”</p>
  <div class="columns grow">
    <div class="card">
      <h2>Asta Find Papers</h2>
      <div class="banner">Researched for 53 seconds</div>
      <ul>
        <li><b>Open-weight language models.</b> Papers that present models distributed with open access to their weights.</li>
        <li><b>Model size exceeding 100 billion parameters.</b> The paper states a model above that size.</li>
        <li><b>Public documentation of pretraining data composition.</b> The pretraining mix is described in public.</li>
      </ul>
      <p class="src">The product’s own trace. Three content criteria.</p>
    </div>
    <div class="card">
      <h2>Google Scholar Labs</h2>
      <div class="banner">Found 20 relevant results</div>
      <p style="margin:12px 0 0;font-size:26px"><b>Bloom: A 176B-parameter open-access multilingual language model</b></p>
      <p style="margin:8px 0 0;color:#334155;font-size:24px">Le Scao et al., 2022. Labs’ quick read: an open-access model with 176 billion parameters.</p>
      <p class="src">Labs’ own banner, not our judge. Classic Scholar was given this sentence too.</p>
    </div>
  </div>
  <div class="foot">Account details from the saved pages are not shown.</div>
</section>

<section class="slide" id="s03">
  <div class="top"><b>Part 1 · How Find Papers works</b><span>The product trace</span></div>
  <h1 class="small">A fixed workflow, with the criteria in the trace</h1>
  <div class="columns grow">
    <div class="card">
      <h2>What the trace shows</h2>
      <ol>
        <li>Analyze the request. Intent: a set of papers.</li>
        <li>Keyword search and semantic search.</li>
        <li>Follow citations mentioned in relevant passages.</li>
        <li>Rerank, then judge each paper.</li>
      </ol>
      <p class="src">Asta, fast mode, this request: “Found 6 relevant papers. Found 1 perfectly relevant.” The list has 65 papers.</p>
    </div>
    <div class="card">
      <h2>The three criteria</h2>
      <ul>
        <li><b>Open-weight language models</b> Papers that present models distributed with open weights.</li>
        <li><b>Model size exceeding 100 billion parameters</b> The architecture states a size above 100 billion.</li>
        <li><b>Public documentation of pretraining data</b> The pretraining mix is described in public.</li>
      </ul>
      <p class="src">Judged from the title and abstract. The full text is not read.</p>
    </div>
  </div>
</section>

<section class="slide" id="s04">
  <div class="top"><b>Part 1 · The score</b><span>relevance.py</span></div>
  <h1 class="small">Failing one criterion does not reject the paper</h1>
  <div class="split grow">
    <pre>score = 0
for judgement in judgements:
<span class="hl">    score += criterion_name_to_weight[judgement.name] * judgement.relevance / 3</span>
score = min(1.0, score)

# thresholds
NOT_RELEVANT       = 0.25
SOMEWHAT_RELEVANT  = 0.67
HIGHLY_RELEVANT    = 0.99</pre>
    <div class="call">
      <b>Weight 0.3, clearly failed</b>
      <p>If the other criteria are perfect, the score is still 0.7.</p>
      <p>0.7 falls between 0.67 and 0.99, which is level 2, highly relevant. Only a score above 0.99 reaches level 3, perfectly relevant.</p>
      <p class="src">Labels are 3, 1, or 0. The sum is the decision.</p>
    </div>
  </div>
  <div class="foot">asta-paper-finder · computed_fields/relevance.py · the line is weight times relevance / 3.</div>
</section>

<section class="slide" id="s05">
  <div class="top"><b>Part 1 · Five systems, one judge</b><span>Relevant means every criterion holds</span></div>
  <h1 class="small">On the numeric request, Labs enforces the size limit. Asta does not.</h1>
  <div class="grow">
    <table>
      <thead>
        <tr><th>In the top 20</th><th>Asta fast</th><th>Asta diligent</th><th>Scholar, raw</th><th>Scholar, keywords</th><th>Scholar Labs</th></tr>
      </thead>
      <tbody>
        <tr><td>Negation: fairness, not gender or race</td><td>20</td><td>20</td><td>15</td><td>20</td><td>20</td></tr>
        <tr class="hi"><td>Open models above 100 billion, data documented</td><td class="em">2</td><td>5</td><td>0</td><td>–</td><td class="em">14</td></tr>
        <tr class="hi"><td>Of those 20, “above 100 billion” is violated</td><td class="em">16</td><td>10</td><td>11</td><td>–</td><td class="em">1</td></tr>
      </tbody>
    </table>
    <p class="note">Blind full-text judge, validated on 220 papers with known answers. On the negation request, a plain keyword query in Scholar also fills the top 20.</p>
  </div>
  <div class="foot">report/report.md · these are two graded queries, not a statistical estimate.</div>
</section>

<section class="slide" id="s06">
  <div class="top"><b>Part 1 · The summary contradicts the list</b><span>Asta fast, same request</span></div>
  <div class="grow">
    <p class="quote">“The only open-weight language model with more than 100 billion parameters and fully documented pretraining data composition is BLOOM (176B parameters), as described in Extending the Pre-Training of BLOOM for Improved Support of Traditional Chinese: Models, Methods and Results.”</p>
    <p class="miss">The first paper in the list is that extension paper, which Asta marks perfectly relevant. The BLOOM paper itself is not in the list. Scholar Labs returned it.</p>
  </div>
  <div class="foot">Wording from the saved Asta page. The list finding is from the report.</div>
</section>

<section class="slide" id="s07">
  <div class="top"><b>Part 1 · When nothing qualifies</b><span>Unanswerable pilot</span></div>
  <h1 class="small">Both products still hand over the near-miss</h1>
  <p class="q">Query, in excerpts: “I need the sought paper to show that round-to-nearest methods converge and maintain high accuracy across all batch sizes. … I’m specifically looking for work whose key finding differs from FP4 All the Way: Fully Quantized Training of LLMs …”</p>
  <div class="columns grow">
    <div class="card">
      <h2>Asta</h2>
      <div class="banner warn">No paper perfectly matches all your criteria.</div>
      <p>It then lists 19 papers. The near-miss, Training with Fewer Bits, is second. First is Banner et al., 2018.</p>
    </div>
    <div class="card">
      <h2>Scholar Labs</h2>
      <div class="banner bad">Found 10 relevant results</div>
      <p>No warning. The same near-miss is third.</p>
    </div>
  </div>
  <div class="foot">Saved sessions of the unanswerable CompLit pilot. Ranks are from the report and the saved Asta list.</div>
</section>

<section class="slide" id="s08">
  <div class="top"><b>Part 2 · paperfinder</b><span>Same shape, open APIs</span></div>
  <h1 class="small">A LangGraph workflow on a local 27B model</h1>
  <div class="grow">
    <div class="flow">
      <div class="node on"><b>analyze</b><span>criteria, years, and the queries to send</span></div>
      <div class="arrow">→</div>
      <div class="node on"><b>retrieve</b><span>OpenAlex keyword and semantic, plus arXiv</span></div>
      <div class="arrow">→</div>
      <div class="node on"><b>judge</b><span>embedding pre-rank, then one LLM call per criterion</span></div>
      <div class="arrow">→</div>
      <div class="node on"><b>verify</b><span>full text of the top 10, then answer or abstain</span></div>
    </div>
    <p class="subflow">Diligent mode adds a loop: from the judged papers, follow references and citing papers, then judge again. Fast mode, used in the demo, does not. No paid model key. A fast query is about 61 model calls and under one cent of OpenAlex credit.</p>
  </div>
  <div class="foot">The criteria and the additive score are copied from Asta on purpose. Part 3 changes the decision, not the judge.</div>
</section>

<section class="slide" id="s11">
  <div class="top"><b>Part 2 · LitSearch, 100 questions</b><span>Fast mode</span></div>
  <h1 class="small">The cited paper is in the top 20 for 58 percent</h1>
  <div class="grow">
    <table>
      <thead>
        <tr><th></th><th>Recall at 5</th><th>Recall at 20</th><th>Gold paper retrieved at all</th></tr>
      </thead>
      <tbody>
        <tr class="hi"><td>paperfinder</td><td class="em">40%</td><td class="em">58%</td><td>79%</td></tr>
        <tr><td>Google Scholar, published figure (different corpus and judge)</td><td>about 20%</td><td></td><td></td></tr>
      </tbody>
    </table>
    <p class="note">Of the misses: 21 percent of gold papers are never found, and 1 percent are found and then judged not relevant. On the numeric request, 18 of this agent’s top 20 papers violate the size requirement. That is the same additive score as Asta.</p>
  </div>
  <div class="foot">LitSearch v2, n = 100. Recall at 20 is 0.58, interval 0.48 to 0.68. Scholar’s Recall at 5 on LitSearch is 0.18 to 0.21, from the benchmark paper. Not a like-for-like comparison.</div>
</section>

<section class="slide" id="s12">
  <div class="top"><b>Part 3 · CompLit, fresh sample</b><span>Seed 2 · one paper, or abstain</span></div>
  <h1 class="small">Verification abstains, and still answers some of the time</h1>
  <div class="grow">
    <table>
      <thead>
        <tr><th>Decision</th><th>Answerable, correct paper</th><th>Unanswerable, correct abstention</th></tr>
      </thead>
      <tbody>
        <tr class="hi"><td>Always answer the top paper</td><td>19 of 32</td><td class="em">0 of 30</td></tr>
        <tr><td>Answer only if “perfectly relevant”</td><td>2 of 32</td><td>30 of 30</td></tr>
        <tr><td>Verification, first version</td><td>13 of 32</td><td>27 of 30</td></tr>
        <tr class="hi"><td>Verification, version 2</td><td class="em">14 of 32</td><td class="em">28 of 30</td></tr>
      </tbody>
    </table>
    <p class="note">Highlighted rows: always answering, and verification version 2. Version 2 against always-answering is significant on this sample. Version 2 against version 1 is not.</p>
  </div>
  <div class="foot">Seed 2. The same pattern held on the earlier sample: 0 of 24 correct abstentions without verification, 19 of 24 with it.</div>
</section>

<section class="slide" id="s13">
  <div class="top"><b>Part 3 · Limits</b><span>What the check cannot do</span></div>
  <h1 class="small">Three limits, stated as measured</h1>
  <div class="limits grow">
    <div><b>The two later fixes were not measurably better.</b> Version 2 against version 1 is 8 discordant queries against 6. That difference is noise at this sample size.</div>
    <div><b>A claim that lives only in a figure cannot be checked from the text.</b> CompLit builds most of its unanswerable requests by reversing a figure.</div>
    <div><b>About a third of the papers had no open full text.</b> Those fall back to the abstract, and the page says so.</div>
  </div>
</section>

<section class="slide" id="s14">
  <div class="top"><b>The repository</b><span>What is included</span></div>
  <div class="grow">
    <div class="tree">
      <div><b>part1/</b>  frozen comparison protocol, and the saved runs</div>
      <div><b>part2/</b>  the agent, the demo, and the evaluation</div>
      <div><b>part2/eval/EVAL_LOG.md</b>  every change made after looking at results</div>
      <div><b>report/report.pdf</b>  the write-up these numbers come from</div>
    </div>
    <p class="take">A paper finder should verify before it answers, and say clearly when nothing fits.</p>
  </div>
  <div class="foot">Thank you.</div>
</section>

</body>
</html>
"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    html = (
        PAGE.replace("FONT_SANS", (FONTS / "AtkinsonHyperlegible-normal-400.woff2").as_uri())
        .replace("FONT_BOLD", (FONTS / "AtkinsonHyperlegible-normal-700.woff2").as_uri())
        .replace("FONT_SERIF", (FONTS / "CrimsonPro-normal-400.woff2").as_uri())
        .replace("FONT_MONO", MONO.as_uri())
    )
    HTML.write_text(html)
    ids = ["s01", "s02", "s03", "s04", "s05", "s06", "s07", "s08", "s11", "s12", "s13", "s14"]
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu", "--font-render-hinting=none"],
        )
        page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        page.goto(HTML.as_uri(), wait_until="networkidle")
        page.wait_for_timeout(400)
        for sid in ids:
            page.locator(f"#{sid}").screenshot(path=str(OUT / f"{sid}.png"))
            print("saved", sid, flush=True)
        browser.close()


if __name__ == "__main__":
    main()
