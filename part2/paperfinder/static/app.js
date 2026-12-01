"use strict";
/* paperfinder demo UI. Plain DOM, no dependencies. Every server string goes through textContent
   (see h()), never innerHTML. Rules: part2/design-system/paperfinder/MASTER.md */
(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const $ = id => document.getElementById(id);

  // ---------- tiny DOM helpers ----------
  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid);
    return el;
  }
  function icon(name, cls = "") {
    const s = document.createElementNS(SVG_NS, "svg");
    s.setAttribute("class", `icon ${cls}`.trim());
    s.setAttribute("aria-hidden", "true");
    const u = document.createElementNS(SVG_NS, "use");
    u.setAttribute("href", `#i-${name}`);
    s.append(u);
    return s;
  }
  const clear = el => { while (el.firstChild) el.firstChild.remove(); return el; };
  const safeUrl = u => (/^https?:\/\//i.test(u || "") ? u : null);
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  const num = x => (Number.isFinite(+x) ? String(+(+x).toFixed(2)) : String(x));

  // ---------- vocabulary: [badge kind, word, icon] ----------
  const LEVEL = { 3: ["perfect", "perfect", "check2"], 2: ["ok", "high", "check"], 1: ["mid", "somewhat", "tilde"] };
  const REL = { ...LEVEL, 0: ["unk", "not relevant", "x"] };
  const VERDICT = {
    satisfied: ["ok", "satisfied", "check"], partial: ["mid", "partial", "tilde"],
    not_satisfied: ["bad", "not satisfied", "x"], unknown: ["unk", "unknown", "help"],
  };
  const STATUS = {
    verified: ["ok", "verified", "check"], likely: ["mid", "one criterion open", "tilde"],
    refuted: ["bad", "refuted", "x"], uncertain: ["unk", "uncertain", "help"],
    none: ["unk", "not checked", "minus"],
  };
  function badge([kind, word, ic], note) {
    return h("span", { class: `badge badge--${kind}` }, icon(ic), word, note ? h("small", {}, ` ${note}`) : null);
  }

  // ---------- examples ----------
  const EXAMPLES = [
    { label: "Broad topic", hint: "Set of papers, fast mode",
      query: "papers that use contrastive learning to pretrain code search models" },
    { label: "Constraints, answer found", hint: "Verified papers, with quotes",
      query: "I'm building a critique of persistent-state agents. The paper must focus on contextual privacy and evaluate how information flows from memory, giving me a concrete open problem to attack. I need something that differs in governance coverage from 'A Survey on Long-Term Memory Security in LLM Agents: Attacks, Defenses, and Governance Across the Memory Lifecycle', and it should come from 2026 on arXiv." },
    { label: "Constraints no paper meets", hint: "The agent abstains and shows near-misses",
      query: "I'm working on solving partial differential equations with neural networks across complex geometries, and I need the approach that uses a learned gating mechanism to automatically decompose the domain into overlapping regions with partition-of-unity weights. That adaptive soft decomposition strategy with weighted averaging at interfaces is exactly what I need to handle my problem's irregular boundaries without manual subdomain specification. The gating network should generate weights that sum to one across subnets, and the interface constraints between neighboring subdomains must be handled through weighted averaging rather than variational loss. The sought method should use L-BFGS first and then apply Adam as the finetuning step. I'm looking for the method where a shared network feeds into multiple distinct subnets, with the gating network producing spatial decomposition that separates inner and outer domains." },
  ];

  // ---------- run state ----------
  const MODE_ROUNDS = 2; // mirrors agent.MODES["diligent"].rounds
  const STAGES = [
    { id: "analyze", label: "Understand" },
    { id: "retrieve", label: "Retrieve" },
    { id: "judge", label: "Judge" },
    { id: "expand", label: "Expand", when: r => r.mode === "diligent" },
    { id: "verify", label: "Check criteria", when: r => r.verify },
  ];
  const STATE_ICON = { pending: "circle", running: "spin", done: "check", skipped: "minus", failed: "alert" };
  const STATE_WORD = { pending: "waiting", running: "running", done: "done", skipped: "not used", failed: "failed" };
  let run = null;
  let lastQuery = "";

  function setBusy(busy) {
    $("go").disabled = busy;
    $("go-label").textContent = busy ? "Searching…" : "Search";
    $("stop").hidden = !busy;
    $("results-wrap").setAttribute("aria-busy", String(busy));
  }

  function setStage(id, state, stat) {
    const st = run.stages[id];
    if (!st) return;
    st.state = state;
    st.el.className = `step step--${state}`;
    st.el.querySelector("use").setAttribute("href", `#i-${STATE_ICON[state]}`);
    st.el.querySelector(".step__state").textContent = STATE_WORD[state];
    if (stat != null) st.el.querySelector(".step__stat").textContent = stat;
  }
  function startNext(afterId) {
    const ids = Object.keys(run.stages);
    const next = ids.slice(ids.indexOf(afterId) + 1).find(id => run.stages[id].state === "pending");
    if (next) setStage(next, "running");
  }
  function settleStages(finalState) {
    for (const [id, st] of Object.entries(run.stages)) {
      if (st.state === "running") setStage(id, finalState === "stopped" ? "skipped" : "done", finalState === "stopped" ? "Stopped" : null);
      else if (st.state === "pending") setStage(id, "skipped");
    }
  }
  const live = text => { $("live").textContent = text; };

  // ---------- stream events ----------
  function onStep(ev) {
    run.trace.textContent += `[${num(ev.t)} s] ${ev.step} ${JSON.stringify(ev, (k, v) => (k === "t" || k === "step" ? undefined : v))}\n`;
    if (retrievalFailed() && ["judge", "expand", "verify"].includes(ev.step)) return; // nothing was retrieved: keep those stages "not used"
    switch (ev.step) {
      case "analyze": {
        run.intent = ev.intent;
        renderUnderstood(ev);
        setStage("analyze", "done", `${plural(ev.criteria.length, "criterion", "criteria")}`);
        if (run.stages.expand && ev.intent !== "set") setStage("expand", "skipped", "Not used for single-paper queries");
        setStage("retrieve", "running");
        live(`Query understood with ${plural(ev.criteria.length, "criterion", "criteria")}. Retrieving candidates.`);
        break;
      }
      case "retrieve": {
        const total = ev.channels.length, failed = run.errors.length;
        run.retrieval = { total, failed, pool: ev.pool };
        if (retrievalFailed()) {
          setStage("retrieve", "failed", `no candidates; ${failed} of ${plural(total, "search", "searches")} failed`);
          live("No candidate papers were retrieved and some searches failed, so there is nothing to judge.");
          break;
        }
        setStage("retrieve", "done", `${ev.pool} papers in pool from ${total - failed} of ${plural(total, "search", "searches")}${failed ? ` (${failed} failed)` : ""}`);
        setStage("judge", "running");
        live(`Retrieved ${ev.pool} candidate papers. Judging them against the criteria.`);
        break;
      }
      case "judge": {
        const j = run.judge;
        j.n += ev.judged; j.perfect += ev.perfect; j.high += ev.high; j.somewhat += ev.somewhat;
        const stat = `${j.n} judged · ${j.perfect} perfect · ${j.high} high · ${j.somewhat} somewhat`;
        if (ev.round === "initial") {
          setStage("judge", "done", stat);
          startNext("judge");
        } else {
          run.stages.expand && (run.stages.expand.el.querySelector(".step__stat").textContent = `${run.expand.rounds} rounds · +${run.expand.fresh} papers · ${stat}`);
          if (Number(String(ev.round).replace(/\D/g, "")) >= MODE_ROUNDS) { setStage("expand", "done"); startNext("expand"); }
        }
        live(`Judged ${j.n} papers: ${j.perfect} perfect, ${j.high} high, ${j.somewhat} somewhat.`);
        break;
      }
      case "expand":
        run.expand.rounds += 1; run.expand.fresh += ev.new_papers;
        setStage("expand", "running", `round ${ev.round}: +${ev.new_papers} papers, pool ${ev.pool}`);
        live(`Expansion round ${ev.round} added ${ev.new_papers} papers.`);
        break;
      case "verify":
        if (run.stages.expand && run.stages.expand.state === "running") setStage("expand", "done");
        setStage("verify", "done", ev.checked ? `${ev.verified} of ${ev.checked} verified${ev.likely ? `, ${ev.likely} with one criterion open` : ""}` : "no papers to check");
        live(`Checked ${ev.checked} papers in full text: ${ev.verified} satisfy every criterion${ev.likely ? `, ${ev.likely} all but one that the text leaves open` : ""}.`);
        break;
      case "channel_error":
        run.errors.push(String(ev.error));
        $("warnings").append(h("p", { class: "warn" }, icon("warn"), h("span", {}, `${ev.channel}: ${ev.error}`)));
        break;
      default: break;
    }
  }

  // An empty pool is only evidence that nothing exists when no search failed; otherwise the retrieval itself failed.
  const retrievalFailed = () => !!run.retrieval && run.retrieval.pool === 0 && run.retrieval.failed > 0;

  function onResult(r) {
    finish();
    settleStages("done");
    if (retrievalFailed()) {
      live("The search failed: no candidates were retrieved and some retrieval channels returned errors.");
      renderRetrievalFailure();
      return;
    }
    live(`Finished: ${plural(r.papers.length, "paper", "papers")} in ${num(r.latency_s)} s.`);
    renderAnswer(r);
    renderResults(r);
  }

  function renderRetrievalFailure() {
    const budget = run.errors.some(e => /OutOfBudget|credit/i.test(e));
    clear($("error")).append(h("div", { class: "error" },
      h("h2", {}, icon("alert", "icon--lg"), "Retrieval failed: no candidate papers were retrieved"),
      h("p", {}, budget
        ? `OpenAlex credits are exhausted, so ${run.retrieval.failed} of ${run.retrieval.total} searches failed and the rest returned nothing. The balance resets at about 00:00 UTC.`
        : `${run.retrieval.failed} of ${run.retrieval.total} searches returned errors (see the warnings above) and the rest returned nothing.`),
      h("p", {}, "No answer is given: nothing was judged or checked, so the agent can neither list papers nor say that none match."),
      h("button", { type: "button", class: "btn btn--secondary", onclick: () => start(lastQuery) }, "Retry")));
  }

  function onError(m) {
    const server = typeof m.data === "string" && m.data;
    finish();
    settleStages("stopped");
    live("The search failed.");
    clear($("error")).append(h("div", { class: "error" },
      h("h2", {}, icon("alert", "icon--lg"), "The search did not complete"),
      h("p", {}, server || "The connection to the service was lost before the search finished."),
      h("p", {}, "Common causes:"),
      h("ul", {},
        h("li", {}, "The LLM endpoint is unreachable (PF_LLM_BASE_URL)."),
        h("li", {}, "The embedding endpoint is unreachable (PF_EMB_BASE_URL)."),
        h("li", {}, "The OpenAlex daily credit balance is exhausted; it resets at about 00:00 UTC.")),
      h("button", { type: "button", class: "btn btn--secondary", onclick: () => start(lastQuery) }, "Retry")));
  }

  function finish() {
    if (run.es) run.es.close();
    clearInterval(run.timer);
    $("elapsed").textContent = `${((performance.now() - run.t0) / 1000).toFixed(1)} s`;
    setBusy(false);
  }

  // ---------- rendering ----------
  function renderUnderstood(ev) {
    const facts = clear($("facts"));
    facts.append(chip(ev.intent === "set" ? "Looking for a set of papers" : "Looking for a specific paper"));
    if (ev.year_min || ev.year_max) facts.append(chip(`Years ${ev.year_min || "…"}–${ev.year_max || "…"}`));
    if (ev.ranking) facts.append(chip(`Ranked by ${ev.ranking}`));
    for (const v of ev.venues || []) facts.append(chip(`Venue: ${v}`));
    for (const a of ev.authors || []) facts.append(chip(`Author: ${a}`));
    if (ev.title_guess) facts.append(chip(`Title guess: ${ev.title_guess}`));
    clear($("criteria")).append(...ev.criteria.map(c => h("li", { class: "criterion" },
      h("div", {}, h("b", {}, c.name), h("small", {}, `weight ${num(c.weight)}`)),
      h("p", {}, c.description))));
    const body = clear($("queries-body"));
    for (const [title, list] of [["Keyword queries", ev.keyword_queries], ["Semantic queries", ev.semantic_queries]]) {
      if (list && list.length) body.append(h("p", { class: "note queries__title" }, title), h("ul", {}, ...list.map(q => h("li", {}, q))));
    }
    $("understood").hidden = false;
  }
  const chip = text => h("span", { class: "chip" }, h("span", {}, text));
  const fill = pct => { const i = h("i"); i.style.width = `${pct}%`; return i; };

  function renderAnswer(r) {
    const a = r.answer, box = clear($("answer"));
    if (!a || a.status === "unchecked") return; // nothing was checked: neither an answer nor an abstention
    const found = a.status === "found";
    const byKey = new Map(r.papers.map(p => [p.key, p]));
    const el = h("div", { class: `answer answer--${found ? "found" : "none"}` },
      h("div", { class: "answer__head" }, icon(found ? "check2" : "info", "icon--lg"),
        h("div", {}, h("h2", {}, found ? `${plural(a.verified, "verified paper", "verified papers")}${a.likely ? ` + ${a.likely} with one criterion open` : ""}` : "No paper meets every criterion"),
          h("p", { class: "answer__msg" }, a.message),
          found ? null : h("p", { class: "answer__msg" }, "This is a result, not an error: the agent reports what the checked papers do and do not satisfy instead of presenting the closest ones as matches."))));
    if (a.checked) {
      el.append(h("h3", {}, `Criteria coverage among the ${plural(a.checked, "checked paper", "checked papers")}`));
      el.append(h("ul", { class: "coverage" }, ...Object.entries(a.coverage).map(([name, k]) =>
        h("li", {}, h("span", { class: "name" }, name),
          h("span", { class: "bar", "aria-hidden": "true" }, fill(Math.round((100 * k) / a.checked))),
          h("span", { class: "count" }, `${k} of ${a.checked}`, k === 0 ? badge(["mid", "never satisfied", "warn"]) : null)))));
    }
    if (a.near_misses && a.near_misses.length) {
      el.append(h("h3", {}, "Near misses: all criteria but one are satisfied"));
      el.append(h("ul", { class: "nearmiss" }, ...a.near_misses.map(n => {
        const url = safeUrl((byKey.get(n.key) || {}).url);
        return h("li", {},
          h("p", { class: "t" }, url ? h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, n.title) : n.title),
          h("p", {}, badge(VERDICT.not_satisfied), " fails ", h("b", {}, n.fails)),
          n.evidence ? h("blockquote", { class: "quote" }, n.evidence) : null);
      })));
    }
    box.append(el);
  }

  function channelChips(foundBy) {
    const best = new Map();
    for (const [ch, rank] of Object.entries(foundBy || {})) {
      const g = ch.startsWith("kw") ? "keyword" : ch.startsWith("sem") ? "semantic" : ch === "arxiv" ? "arXiv"
        : ch === "title" ? "title lookup" : /^(refs|cites)/.test(ch) ? "citation graph" : ch;
      best.set(g, Math.min(rank, best.get(g) ?? rank));
    }
    return [...best].map(([g, rank]) => chip(`${g} #${rank}`));
  }

  function labelled(label, el) {
    return h("div", {}, h("span", { class: "src" }, `${label} `), el);
  }

  function verdictTable(p, hasVerify) {
    const jc = (p.judgement && p.judgement.criteria) || {};
    const vc = (p.verification && p.verification.criteria) || {};
    // full-text checklist first (verifier v2 checks its own requirement list), then judge-only criteria
    const names = [...new Set([...Object.keys(vc), ...Object.keys(jc)])];
    const vsrc = p.verification && p.verification.source === "fulltext" ? "full text" : "abstract";
    const rows = names.map(name => {
      const j = jc[name], v = vc[name];
      const verdicts = h("div", { class: "stack" });
      const evidence = h("div", { class: "stack" });
      if (j) {
        verdicts.append(labelled("Judge", badge(REL[j.relevance] || REL[0])));
        if (j.snippet) evidence.append(h("div", {}, h("blockquote", { class: "quote" }, j.snippet),
          h("span", { class: "src" }, "title / abstract"),
          j.verified ? null : h("span", { class: "nosrc" }, icon("warn"), "quote not found in text")));
      }
      if (v) {
        verdicts.append(labelled("Check", badge(VERDICT[v.verdict] || VERDICT.unknown)));
        if (v.evidence) evidence.append(h("div", {}, h("blockquote", { class: "quote" }, v.evidence), h("span", { class: "src" }, vsrc)));
      }
      if (!evidence.firstChild) evidence.append(h("span", { class: "src" }, "No quote"));
      return h("tr", {}, h("th", { scope: "row" }, name),
        h("td", { class: "v", "data-label": "Verdict" }, verdicts),
        h("td", { "data-label": "Evidence" }, evidence));
    });
    return h("table", { class: "verdicts" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Criterion"), h("th", { scope: "col" }, hasVerify ? "Verdict (judge / check)" : "Verdict (judge)"), h("th", { scope: "col" }, "Evidence"))),
      h("tbody", {}, ...rows));
  }

  function paperCard(p, rank, hasVerify) {
    const url = safeUrl(p.url);
    const title = url
      ? h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, p.title, " ", icon("ext"), h("span", { class: "sr-only" }, " (opens in a new tab)"))
      : p.title;
    const badges = h("div", { class: "paper__badges" });
    if (LEVEL[p.level]) badges.append(badge(LEVEL[p.level], "match"));
    if (hasVerify) {
      const s = STATUS[p.status || "none"];
      badges.append(badge(s, p.verification && p.verification.source ? `(${p.verification.source === "fulltext" ? "full text" : "abstract"})` : null));
    }
    const meta = h("div", { class: "paper__meta" });
    const bits = [p.year, p.venue, p.cited_by != null ? `cited ${p.cited_by}` : null].filter(x => x != null && x !== "");
    bits.forEach((b, i) => meta.append(h("span", { class: i ? "sep" : "" }, String(b))));
    if (hasVerify && p.baseline_rank != null) meta.append(h("span", { class: "sep" }, `retrieval rank #${p.baseline_rank}`));
    const fb = channelChips(p.found_by);
    if (fb.length) meta.append(h("span", { class: "sep" }, "found by"), ...fb);
    const failed = p.verification && p.verification.error;
    return h("li", { class: "paper" },
      h("div", { class: "paper__head" }, h("span", { class: "paper__rank", "aria-hidden": "true" }, String(rank)),
        h("div", {}, h("h4", { class: "paper__title" }, title), badges, meta)),
      h("div", { class: "paper__body" },
        p.judgement && p.judgement.summary ? h("p", { class: "paper__sum" }, p.judgement.summary) : null,
        failed ? h("p", { class: "warn warn--block" }, icon("warn"), "The full-text verifier failed for this paper.") : null,
        h("details", { class: "more", open: rank <= 5 }, h("summary", {}, "Criteria and evidence"), verdictTable(p, hasVerify))));
  }

  function renderResults(r) {
    const hasVerify = !!r.answer;
    const box = clear($("results"));
    const papers = r.papers;
    const c = r.cost || {};
    $("summary-line").textContent = `${plural(papers.length, "paper", "papers")} in ${num(r.latency_s)} s · ${c.llm_calls ?? 0} LLM calls · ${c.openalex_credits ?? 0} OpenAlex credits`;
    const failedCalls = run.errors.length;
    const incomplete = failedCalls ? ` ${plural(failedCalls, "search call", "search calls")} failed, so the results may be incomplete.` : "";
    $("results-note").textContent = (papers.length === 0 ? "" : hasVerify
      ? `Re-ranked after the full-text check: verified first, refuted last.${r.answer.checked < papers.length ? ` Only the top ${r.answer.checked} were checked; the others are marked “not checked”.` : ""}`
      : "Criteria check is off. Papers are ranked by a title-and-abstract judgement only.") + incomplete;
    $("results-wrap").hidden = false;
    if (!papers.length) {
      box.append(h("div", { class: "empty" }, h("h2", {}, "No relevant papers were found"),
        h("p", {}, `The agent searched ${plural(run.retrieval ? run.retrieval.total : 0, "channel query", "channel queries")} and judged the candidates, but none matched any criterion.${incomplete}`),
        h("ul", {}, h("li", {}, "Try Diligent mode, which also follows citations."), h("li", {}, "Describe the topic with fewer constraints, then add them back one at a time."))));
      return;
    }
    const rank = new Map(papers.map((p, i) => [p, i + 1]));
    const groups = hasVerify
      ? [["Verified", "every criterion satisfied with quoted evidence", papers.filter(p => p.status === "verified"), false],
         ["One criterion open", "no criterion contradicted; the text leaves one criterion undecided", papers.filter(p => p.status === "likely"), false],
         ["Not fully verified", "uncertain or not checked", papers.filter(p => !p.status || p.status === "uncertain"), false],
         ["Refuted", "at least one criterion is contradicted by the text", papers.filter(p => p.status === "refuted"), true]]
      : [["Perfect match", "all criteria", papers.filter(p => p.level === 3), false],
         ["High match", "most criteria", papers.filter(p => p.level === 2), false],
         ["Somewhat relevant", "some criteria", papers.filter(p => p.level === 1), false]];
    for (const [title, note, items, canCollapse] of groups) {
      const collapsed = canCollapse && groups.some(g => !g[3] && g[2].length); // keep a lone group open
      if (!items.length) continue;
      const list = h("ol", { class: "paper-list" }, ...items.map(p => paperCard(p, rank.get(p), hasVerify)));
      const heading = [`${title} (${items.length})`, h("small", {}, note)];
      box.append(collapsed
        ? h("details", { class: "group" }, h("summary", { class: "group-title" }, icon("chev", "chev"), h("h3", { class: "group-title__text" }, heading[0]), heading[1]), list)
        : h("div", {}, h("h3", { class: "group-title" }, heading), list));
    }
  }

  // ---------- control ----------
  function start(query) {
    if (run) { run.es.close(); clearInterval(run.timer); }
    lastQuery = query;
    const mode = document.querySelector('input[name="mode"]:checked').value;
    const verify = $("verify").checked;
    run = { mode, verify, es: null, t0: performance.now(), timer: null, stages: {}, intent: null, errors: [], retrieval: null,
      judge: { n: 0, perfect: 0, high: 0, somewhat: 0 }, expand: { rounds: 0, fresh: 0 }, trace: $("trace") };
    for (const id of ["understood", "results-wrap"]) $(id).hidden = true;
    for (const id of ["answer", "error", "results", "warnings", "trace"]) clear($(id));
    const steps = clear($("stepper"));
    for (const def of STAGES) {
      if (def.when && !def.when(run)) continue;
      const el = h("li", { class: "step step--pending" }, icon("circle", "step__icon"),
        h("div", { class: "step__title" }, h("span", { class: "step__name" }, def.label), h("span", { class: "step__state" }, STATE_WORD.pending)),
        h("p", { class: "step__stat" }));
      steps.append(el);
      run.stages[def.id] = { state: "pending", el };
    }
    $("progress").hidden = false;
    setStage("analyze", "running");
    live("Searching. Analysing the query.");
    setBusy(true);
    run.timer = setInterval(() => { $("elapsed").textContent = `${((performance.now() - run.t0) / 1000).toFixed(1)} s`; }, 100);
    const es = new EventSource(`/api/search/stream?query=${encodeURIComponent(query)}&mode=${mode}&verify=${verify}`);
    run.es = es;
    es.addEventListener("step", m => onStep(JSON.parse(m.data)));
    es.addEventListener("result", m => onResult(JSON.parse(m.data)));
    es.addEventListener("error", onError);
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("examples").append(...EXAMPLES.map(ex => h("li", {},
      h("button", { type: "button", class: "example", onclick: () => { $("q").value = ex.query; $("search-form").requestSubmit(); } },
        h("b", {}, ex.label), h("span", {}, ex.hint)))));
    $("search-form").addEventListener("submit", e => {
      e.preventDefault();
      const q = $("q").value.trim();
      if (q) start(q); else $("q").focus();
    });
    $("q").addEventListener("keydown", e => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") $("search-form").requestSubmit(); });
    $("stop").addEventListener("click", () => {
      if (!run) return;
      finish();
      settleStages("stopped");
      live("Search stopped.");
    });
  });
})();
