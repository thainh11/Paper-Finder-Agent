# paperfinder demo UI: design system (MASTER)

Scope: one page, `paperfinder/static/{index.html, style.css, app.js}`, served by FastAPI. Plain HTML/CSS/JS, no build step, no framework, no CDN at runtime.
Source: `ui-ux-pro-max` searches (Academic Journal palette, Academic/Research font pairing, Swiss Modernism 2.0 + Accessible & Ethical, Data-Dense Dashboard for density only), curated by hand. Generator defaults that do not fit were dropped: "Newsletter / Content First" page pattern, GSAP scroll reveal, hover lift on cards, modals, Google Fonts `@import`, input border `#E2E8F0`.
Dials: variance 3 (centered, minimal), motion 2 (subtle), density 6 (standard, denser inside result cards).

## 1. Principles
1. Evidence is the visual hero: quotes, verdicts and the abstain answer get the most contrast and structure. No decorative imagery.
2. Abstention is a valid result, not an error: it uses the same card language as a found answer, never the error red.
3. State is never conveyed by colour alone: every status has icon + word + colour.
4. Calm: no scroll-triggered reveals, no hover lift, motion only to show progress or expand/collapse.
5. Must work offline and from a bare `uvicorn` run.

## 2. Tokens (CSS custom properties on `:root`)

### Colour (light, primary theme)
| Token | Value | Use |
|---|---|---|
| `--bg` | `#F8FAFC` | page |
| `--card` | `#FFFFFF` | cards, inputs |
| `--fg` | `#0F172A` | text (17.1:1 on bg) |
| `--muted-fg` | `#475569` | meta text (7.2:1) |
| `--muted` | `#E9EEF5` | chips, code-ish blocks |
| `--primary` | `#1E3A5F` | links, headings accents, focus ring (11.5:1 on white) |
| `--on-primary` | `#FFFFFF` | |
| `--accent` | `#B45309` | the single CTA (Search) and citation marks (5.0:1 with white text) |
| `--on-accent` | `#FFFFFF` | |
| `--rule` | `#CBD5E1` | decorative dividers ONLY (1.48:1 on white, fails 3:1) |
| `--control-border` | `#64748B` | input, select, checkbox boundaries (measured 4.76:1 on white, 4.55:1 on bg, 4.08:1 on muted) |

### Status pairs (text on tint, all measured >= 6:1)
| Meaning | Icon + word | Text | Tint |
|---|---|---|---|
| verified / satisfied | check, "verified" / "satisfied" | `#166534` | `#DCFCE7` |
| refuted / not_satisfied | cross, "refuted" / "not satisfied" | `#991B1B` | `#FEE2E2` |
| uncertain / unknown | question mark, "uncertain" / "unknown" | `#475569` | `#E9EEF5` |
| partial / somewhat | tilde, "partial" / "somewhat" | `#854D0E` | `#FEF3C7` |
| perfect (level 3) | double check, "perfect" | `#14532D` | `#BBF7D0` |
| high (level 2) | check, "high" | `#166534` | `#DCFCE7` |
| abstain / no match | info, "no paper meets every criterion" | `--fg` | `--muted` + 4px left border `--accent` |

Dark theme: dropped (owner decision).

### Typography
| Role | Font | Fallback | Size / weight |
|---|---|---|---|
| Paper titles, h1/h2, answer headline | Crimson Pro | `Georgia, "Times New Roman", serif` | 22 / 600 (title), 28 / 600 (h1) |
| Body, controls, meta | Atkinson Hyperlegible | `system-ui, -apple-system, "Segoe UI", sans-serif` | 16 body, 14 meta, never below 12 |
| Trace log, quoted evidence markers | `ui-monospace, SFMono-Regular, Menlo, monospace` | | 13 |

Line height 1.5 body, 1.25 titles. Measure <= 72ch for summaries and quotes. Quoted evidence uses Crimson Pro italic with the accent as a left rule, so a quote is visibly a quote.
Fonts: Crimson Pro (variable, weights 200-900, plus italic) and Atkinson Hyperlegible (400, 700) are self-hosted as Latin-subset woff2 in `static/fonts/` (`font-display: swap`, about 120 KB); the fallback stacks above apply if a file is missing. No Google Fonts request at runtime.

### Space, radius, elevation
- Spacing scale (4px base): `--s1 4, --s2 8, --s3 12, --s4 16, --s5 24, --s6 32, --s7 48`. Cards pad 16-24, dense rows (criteria table) 8-12, row height about 36px.
- Radius: 6px controls and chips, 10px cards. No pill radius on text-bearing chips (label wrapping rule below).
- Elevation: flat. Cards use a 1px border plus at most `0 1px 2px rgba(15,23,42,.06)`. No shadows that change on hover.

### Motion
- Durations 150-250ms, `ease-out`, only on: colour/border transitions, `<details>` open (opacity), progress bar fill.
- Banned: scroll reveal, translate/scale on hover, parallax, auto-scrolling that fights the user.
- `@media (prefers-reduced-motion: reduce)`: all transitions and the progress shimmer off; the final state renders immediately.

## 3. Layout
- Single column, `max-width: 1000px`, centred, side gutter 16px (mobile) / 24px (>= 768px). Breakpoints to verify: 375, 768, 1024, 1440.
- Vertical order: header, query form, progress, criteria, answer, results.
- Results: one card per paper, full width; the criteria table sits under the summary inside a `<details>` (open for the first 5 cards). A side column would leave about 320px for evidence quotes, too narrow to read.
- Sticky elements: none (no sticky header), so keyboard focus is never obscured.

## 4. Components (map to existing data fields)

### 4.1 Query form
Visible `<label>` for the textarea ("Describe the papers you are looking for"), mode `<select>` or segmented radios (`fast` / `diligent`) with a one-line hint of what each does (60 vs 100+ papers, no vs 2 expansion rounds), `verify` checkbox labelled "Check criteria in full text". One primary button "Search" in `--accent`; while running it becomes "Searching..." and is `disabled` with `aria-busy` on the results region. Ctrl/Cmd+Enter submits.

### 4.2 Progress (replaces the raw `#steps` log)
A horizontal stepper built from trace events: `analyze` > `retrieve` > `judge` > `expand` (diligent only) > `verify` (if enabled) > `done`. Each step: icon, name, state (pending / running / done), short stat from the event (retrieve: `pool`; judge: `perfect/high` counts; verify: checked count), elapsed `t`. Stepper wraps on narrow screens. One `role="status"` line announces only the current step and the final summary, not every event. `channel_error` events show as an inline warning chip ("OpenAlex semantic failed: ..."), not a modal. The raw JSON log stays available inside a collapsed `<details>` "Raw trace".

### 4.3 Criteria panel
From `analyze.criteria`: list of chips "name (weight)" with the description in a tooltip-free expandable line (no hover-only info). Heading: "How the query was understood".

### 4.4 Answer / abstain block (Part 3 centrepiece)
- `answer.status == "found"`: headline "Verified: N of M checked papers satisfy every criterion", status pair `verified`, then `answer.message`.
- `answer.status == "none"`: headline "No checked paper satisfies every criterion", abstain styling (neutral + accent rule, info icon), message, then:
  - coverage row from `answer.coverage` and `answer.gaps`: per criterion "k of M papers satisfy it", criteria with 0 flagged as "never satisfied";
  - near-miss list from `answer.near_misses`: title, "fails <criterion>", the quote as evidence.
- Region is `role="status"`; the block is focused-not, but announced once.

### 4.5 Paper card
- Row 1: rank, title (Crimson Pro, link, `rel="noopener noreferrer"`, opens new tab; titles are never truncated), level badge (perfect/high/somewhat), verification status badge with source ("full text" / "abstract").
- Row 2 (meta, muted): year, venue, "cited N", "found by" channel chips (e.g. `openalex-semantic`, `arxiv`).
- Row 3: `judgement.summary` (<= 72ch).
- Criteria table: one row per criterion: verdict badge (icon + word), criterion name, evidence quote. Judge snippets that did not verify show an explicit "quote not found in text" tag. Verifier evidence is shown only when `quote_found`.
- Details (`<details>`): full abstract is not in the payload, so omit; keep only what the API returns.
- Groups: with the check on, "Verified", "Not fully verified" (uncertain or not checked) and "Refuted" (collapsed, unless it is the only group); with the check off, by level: "Perfect match", "High match", "Somewhat relevant".

### 4.6 Empty, error, loading
- Initial: three example queries as buttons (one standard, one UNMET) so a reviewer can try the service without thinking.
- SSE `error`: inline error block with the message, the likely cause (e.g. OpenAlex budget < 400 credits, LLM endpoint down), and a "Retry" button. Never a blank page.
- Zero papers: say what was tried (channels, pool size) and suggest `diligent` or a broader description.
- Long wait: the stepper plus elapsed time is the loading state; no spinner-only waiting. Result list reserves its space, no layout jump when results arrive.

### 4.7 Compact labels
Chips and badges: `white-space: nowrap`, `min-width: 0`, ellipsis on overflow, icon `flex-shrink: 0`; collections use `flex-wrap` with gap 8px. Never a fixed-height row that clips content.

## 5. Accessibility (WCAG 2.2 AA as the target)
- Contrast: text >= 4.5:1, meaningful icons and control borders >= 3:1; `--rule` never carries meaning.
- Focus: `:focus-visible` 3px ring in `--primary` with 2px offset on every control and link; no `outline: none` without replacement.
- Keyboard: every action reachable by Tab; `<details>`/`<summary>` for disclosure (native semantics); no hover-only content.
- Semantics: landmarks (`header`, `main`), one `h1`, results as an ordered list, criteria as a real `<table>` with `<th scope>`; icon-only buttons have `aria-label`; decorative icons `aria-hidden="true"`.
- Live regions: one `role="status"` for progress, one for the answer; do not make every event a live region.
- Language and encoding: `lang="en"` (queries and papers are English); UI strings in English to match the report and video.
- Targets: interactive controls >= 44px high on touch widths.
- Reduced motion: see section 2.
- Escape all server strings (titles, quotes) before inserting into HTML; use `textContent` or an `esc()` helper, never raw `innerHTML` for data.

## 6. Icons
Inline SVG only, one family (Lucide-style, 1.75px stroke, 16 and 20px sizes), stored once as `<symbol>` in `index.html` and referenced with `<use>`. No emoji, no icon font, no CDN. Needed: check, double-check, x, help, tilde, info, warning, external-link, chevron, search, clock.

## 7. File structure and conventions
```
paperfinder/static/
  index.html   markup, SVG <symbol> sprite, <link rel=stylesheet>, <script src=app.js defer>
  style.css    :root tokens, base, components in the order of section 4
  app.js       small pure render functions: renderStepper, renderCriteria, renderAnswer, renderPaper, esc
  fonts/       optional woff2
```
`service.py` currently reads one HTML file into memory; it must serve the three files (and fonts) from `static/` via a static mount while `/` still returns `index.html`. API and SSE contract unchanged.
CSS: custom properties, BEM-ish flat class names (`.paper`, `.paper__title`, `.badge--verified`), no utility framework, no preprocessor. JS: no dependencies, no global mutable state beyond one `state` object per search, `EventSource` closed on `result`/`error`.

## 8. Anti-patterns (do not do)
- Red used for "abstained" or for ordinary low relevance; red is only for `refuted` and real errors.
- Colour-only status, hover-only information, tooltip-only criteria.
- Scroll reveals, lift-on-hover, gradients, glassmorphism, large hero, marketing copy.
- Truncating evidence quotes without an expand control; showing a quote that failed the grounding check as if verified.
- Runtime requests to third-party hosts (fonts, icons, CSS).

## 9. Pre-delivery checklist (web, desktop-first)
- [ ] Every status shows icon + word + colour; all text pairs >= 4.5:1, control borders >= 3:1 (re-measured, not assumed)
- [ ] Keyboard-only run-through: form, mode, submit, expand a card, retry; focus always visible
- [ ] `prefers-reduced-motion` honoured
- [ ] 375 / 768 / 1024 / 1440 px: no horizontal scroll, no clipped chips, no layout jump on result arrival
- [ ] Found, abstain (UNMET), zero-result, SSE error, and diligent (with `expand`) states each rendered with real saved or live data
- [ ] No network request except `/api/*` and same-origin static files
- [ ] Server strings escaped; a title containing `<`, `&`, quotes renders as text
- [ ] README run instructions still correct (`uvicorn paperfinder.service:app`, demo at `/`)

## 10. Decisions (owner, 2026-11-26)
1. Fonts self-hosted (done, section 2).
2. Dark theme: dropped.
3. UI language: English.
