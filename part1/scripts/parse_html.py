"""Parse saved HTML (runs/raw/<run_id>.html) of Asta, Google Scholar and Scholar Labs, and cross-check run records.

The run JSON (runs/<run_id>.json) is what the pipeline consumes. This module independently re-derives
`results`, `trace` and `system_messages` from the saved page, so any transcription mistake or page change
shows up as a diff. It never overwrites a run file.

  python scripts/parse_html.py check [run_id ...]     compare parsed pages with run JSON, validate schema fields
  python scripts/parse_html.py show  <run_id>         print what the parser extracts
  python scripts/parse_html.py export                 write runs/parsed/<run_id>.json (criteria, labels, messages)

Known gaps (need a page with results to implement; reported as warnings, never guessed):
  * Scholar Labs result cards (only the 0-result page has been seen)
  * Asta per-paper relevance labels / explanations for multi-paper lists
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

from common import RUNS, norm_title

YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
TYPE_PREFIX = re.compile(r"^\s*\[(?:PDF|HTML|BOOK|B|CITATION|C)\]\s*", re.I)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def block_lines(box) -> list[str]:
    """Visible text of `box`, one line per block element (inline links stay in their sentence)."""
    lines: dict[int, list[str]] = {}
    order: list[int] = []
    for node in box.find_all(string=True):
        t = _clean(str(node))
        if not t:
            continue
        blk = node.find_parent(["div", "li", "p", "h1", "h2", "h3", "ul"])
        key = id(blk)
        if key not in lines:
            lines[key] = []
            order.append(key)
        lines[key].append(t)
    return [" ".join(lines[k]) for k in order]


def system_of(html: str) -> str:
    if "scholar_labs" in html[:600] or "Current session" in html[:60000] and "gs_as_np" in html:
        return "scholar_labs"
    if "Google Scholar" in html[:400]:
        return "gs"
    if "Ai2 Asta" in html[:400]:
        return "asta"
    return "unknown"


# ------------------------------------------------------------------ Google Scholar and Scholar Labs cards
def _gs_card(card, rank: int) -> dict | None:
    h3 = card.select_one("h3.gs_rt")
    if h3 is None:
        return None
    for sp in h3.select("span.gs_ctg2, span.gs_ctc"):
        sp.decompose()
    a = h3.select_one("a")
    title = TYPE_PREFIX.sub("", _clean(h3.get_text("")))
    meta = _clean(card.select_one(".gs_a").get_text(" ")) if card.select_one(".gs_a") else ""
    parts = [p.strip() for p in meta.split(" - ")]
    venue = year = None
    if len(parts) >= 2:
        m = YEAR_RE.search(parts[1])
        year = int(m.group(1)) if m else None
        venue = None if YEAR_RE.fullmatch(parts[1]) else (re.sub(r",?\s*(?:19|20)\d{2}\s*$", "", parts[1]).strip(", ") or None)
    snip = card.select_one(".gs_rs")
    return {"rank": rank, "title": title, "url": a["href"] if a and a.has_attr("href") else None,
            "authors": parts[0] if parts and parts[0] else None, "year": year, "venue": venue,
            "snippet": " ".join(block_lines(snip)) if snip else None}


def parse_gs(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    out = {"system": "gs", "results": [], "system_messages": [], "trace": [], "warnings": []}
    low = html.lower()
    if "unusual traffic" in low or "g-recaptcha" in low or "not a robot" in low:
        out["warnings"].append("CAPTCHA / unusual-traffic page: this run must be marked blocked")
    for card in soup.select("div.gs_r.gs_or"):
        r = _gs_card(card, len(out["results"]) + 1)
        if r:
            out["results"].append(r)
        else:
            out["warnings"].append("a result card has no title element")
    tot = soup.select_one("#gs_ab_md")
    out["total_text"] = _clean(tot.get_text(" ")) if tot else None
    if not out["results"] and "did not match any articles" not in low:
        out["warnings"].append("no result cards found")
    return out


def parse_labs(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    out = {"system": "scholar_labs", "results": [], "system_messages": [], "trace": [], "warnings": []}
    n = soup.select_one("div.gs_as_np_tl")
    found = _clean(n.get_text(" ")) if n else ""
    if found:
        out["system_messages"].append(found)
    for msg in soup.select("div.gs_as_cp_msg"):  # a notice and its "Suggestions" list share a container
        box = msg.parent.parent or msg.parent or msg
        if "gs_vis" in (msg.parent.get("class") or []) and "gs_vis" in (box.get("class") or []):  # else hidden in the DOM
            out["system_messages"] += block_lines(box)
            break
    m = re.search(r"Found (\d+) relevant", found)
    out["n_found"] = int(m.group(1)) if m else None
    for wrap in soup.select("div.gs_as_r"):
        card = wrap.select_one("div.gs_r.gs_or") or wrap
        r = _gs_card(card, len(out["results"]) + 1)
        if r is None:
            out["warnings"].append("a Labs card has no title element")
            continue
        r["system_explanation"], r["snippet"] = r.pop("snippet"), None  # in Labs, .gs_rs is Google's per-paper explanation
        out["results"].append(r)
    out["more_results_button"] = any(re.fullmatch(r"More results", b.get_text(strip=True)) and "gs_vis" in b.get("class", [])
                                     for b in soup.find_all(["button", "a"]))
    if out["n_found"] is None:
        out["warnings"].append("no 'Found N relevant results' line: page not finished loading, or layout changed")
    elif out["n_found"] != len(out["results"]):
        out["warnings"].append(f"page says {out['n_found']} results but {len(out['results'])} cards parsed")
    if out["more_results_button"] and len(out["results"]) < 20:
        out["warnings"].append(f"only {len(out['results'])} papers shown and a 'More results' button is visible: "
                               "SOP step 5 requires clicking it until 20 papers or no button")
    return out


# ------------------------------------------------------------------ Asta
def _merge_lines(strings: list[str]) -> list[str]:
    out: list[str] = []
    for s in strings:
        if out and (out[-1].endswith(":") or s[:1] in "\"'“"):
            out[-1] = f"{out[-1]} {s}"
        else:
            out.append(s)
    return out


REL_LABEL = re.compile(r"^(Perfectly|Highly|Somewhat|Not) Relevant:?$")


def _asta_turns(soup) -> list[dict]:
    """Split the thread into turns: user bubble, then one steps bubble and one answer bubble."""
    turns, cur = [], None
    for b in soup.select("[data-testid=message-bubble]"):
        for junk in b.select("[data-testid=inline-chip-widget], [data-track-name^=inline__paper]"):
            junk.decompose()  # paper chips and the "View N Paper(s)" button are not message text
        strings = [_clean(x) for x in b.stripped_strings if _clean(x)]
        if strings and strings[0] == "U":  # user avatar
            cur = {"user": strings[-1], "assistant": []}
            turns.append(cur)
        elif cur is not None:
            cur["assistant"].append(b)
    return turns


def _asta_card(c, rank: int) -> dict:
    a = c.select_one("a[href*='CorpusId'], a[href*='semanticscholar.org/paper']")
    strings = [_clean(s) for s in c.stripped_strings if _clean(s)]
    title = _clean(a.get_text(" ")) if a else (strings[0] if strings else "")
    names = [_clean(x.get_text(" ")) for x in c.select("a[href*='/author/']")]
    trunc = next((s for s in strings if re.fullmatch(r"\+\d+ authors?", s, re.I)), None)
    bullets = [j for j, s in enumerate(strings) if s == "•"]
    venue = year = None
    if bullets:
        tail = [s for s in strings[bullets[0]:] if s != "•"]
        yi = next((k for k, s in enumerate(tail) if re.fullmatch(r"(?:19|20)\d{2}", s)), None)
        year = int(tail[yi]) if yi is not None else None
        venue = " ".join(tail[:yi]) if yi else (tail[0] if tail and year is None else None)
    cites = next((int(m.group(1).replace(",", "")) for s in strings for m in [re.match(r"Cited by ([\d,]+)", s)] if m), None)
    label = expl = None
    crit: list[str] = []
    li = next((k for k, s in enumerate(strings) if REL_LABEL.match(s)), None)
    if li is not None:
        label = strings[li].rstrip(":")
        expl = strings[li + 1] if li + 1 < len(strings) else None
        end = next((k for k, s in enumerate(strings) if s == "Show Evidence"), len(strings))
        crit = strings[li + 2:end]
    return {"rank": rank, "title": title, "url": a["href"] if a else None, "authors": ", ".join(strings[1:bullets[0]]) if bullets else None,
            "author_names": names, "authors_truncated": trunc, "year": year, "venue": venue,
            "system_relevance": label, "system_explanation": expl, "system_criteria": crit,
            "paper_id": c.get("data-paper-id"), "cited_by": cites}


def parse_asta(html: str, turn: str = "first") -> dict:
    """turn: 'first' for asta_fast (page saved before the follow-up), 'last' for asta_diligent (page after it)."""
    soup = BeautifulSoup(html, "html.parser")
    out = {"system": "asta", "results": [], "system_messages": [], "trace": [], "warnings": []}
    turns = _asta_turns(soup)
    if not turns:
        out["warnings"].append("no conversation turns found")
        return out
    t = turns[0] if turn == "first" else turns[-1]
    out["query"], out["n_turns"] = t["user"], len(turns)
    asst = t["assistant"]
    if turn == "first" and len(turns) > 1:
        out["warnings"].append("page has a follow-up turn but the first turn was parsed; the paper list is the LATEST one")
    steps_b = asst[0] if len(asst) >= 2 else None
    answer_b = asst[-1] if asst else None
    if steps_b is not None:
        text = [_clean(s) for s in steps_b.stripped_strings if _clean(s)]
        if text and text[0].startswith("Researched for"):
            m = re.search(r"Researched for (?:(\d+)m )?(\d+)\s*s", text[0])
            out["researched_s"] = (int(m.group(1) or 0) * 60 + int(m.group(2))) if m else None
            text = text[1:]
        out["trace"] = _merge_lines([x for x in text if x not in ("Collapse steps", "Expand steps", "View steps")])
    if answer_b is not None:
        bullets = [_clean(li.get_text(" ")) for li in answer_b.select("ul.md-ul li")]
        for ul in answer_b.select("ul.md-ul"):
            ul.decompose()  # the "key works" bullet list is kept apart from the message text
        out["system_messages"] = block_lines(answer_b)
        out["message_bullets"] = bullets
    pc = soup.select_one("#papers-content")
    cards = pc.select("div[data-paper-id]") if pc else []
    for i, c in enumerate(cards, 1):
        out["results"].append(_asta_card(c, i))
    count = next((int(m.group(1)) for s in soup.stripped_strings for m in [re.fullmatch(r"(\d+) Papers?", s.strip())] if m), None)
    out["n_listed"] = count
    if count is not None and len(cards) < min(count, 20):
        out["warnings"].append(f"page lists {count} papers but only {len(cards)} cards are in the DOM (need 20)")
    if not cards:
        out["warnings"].append("no paper cards found")
    return out


def parse(path: Path, condition: str = "") -> dict:
    html = Path(path).read_text()
    kind = system_of(html)
    if kind == "asta":
        return parse_asta(html, "last" if condition == "asta_diligent" else "first")
    return {"gs": parse_gs, "scholar_labs": parse_labs}.get(kind, lambda h: {
        "system": kind, "results": [], "system_messages": [], "trace": [], "warnings": ["unknown page type"]})(html)


# ------------------------------------------------------------------ cross-check
REQUIRED = ["run_id", "condition", "query_text", "started_at", "latency_s", "results", "raw_capture"]
CONDITIONS = {"asta_fast", "asta_diligent", "gs_raw", "gs_kw", "scholar_labs", "asta_oss"}


def check_record(rec: dict) -> list[str]:
    errs = [f"missing field {k}" for k in REQUIRED if k not in rec]
    if rec.get("condition") not in CONDITIONS:
        errs.append(f"bad condition {rec.get('condition')!r}")
    if not isinstance(rec.get("latency_s"), (int, float)):
        errs.append("latency_s is not a number")
    ranks = [r.get("rank") for r in rec.get("results", [])]
    if ranks != list(range(1, len(ranks) + 1)):
        errs.append(f"ranks not 1..n: {ranks[:25]}")
    if len(ranks) > 20:
        errs.append(f"{len(ranks)} results stored; protocol keeps the top 20")
    for r in rec.get("results", []):
        if not r.get("title"):
            errs.append(f"rank {r.get('rank')}: empty title")
    for p in rec.get("raw_capture", []):
        if not (RUNS.parent / p).exists():
            errs.append(f"raw_capture file missing: {p}")
    return errs


def _keep(lines: list[str]) -> list[str]:
    """Message lines minus UI residue the operator may or may not have copied."""
    return [re.sub(r"\s*Key works include:?\s*$", "", l) for l in lines if not re.fullmatch(r"View \d+ Papers?", l)]


def compare(rec: dict, parsed: dict) -> list[str]:
    diffs = []
    mine, theirs = rec.get("results", []), parsed["results"][:20]
    if len(mine) != len(theirs):
        diffs.append(f"result count: JSON {len(mine)} vs HTML {len(theirs)}")
    for a, b in zip(mine, theirs):
        if norm_title(a["title"]) != norm_title(b["title"]):
            diffs.append(f"rank {a['rank']} title: JSON {a['title']!r} vs HTML {b['title']!r}")
        if (a.get("url") or "") != (b.get("url") or ""):
            diffs.append(f"rank {a['rank']} url differs")
        if a.get("year") != b.get("year"):
            diffs.append(f"rank {a['rank']} year: JSON {a.get('year')} vs HTML {b.get('year')}")
        if parsed["system"] == "asta" and (a.get("system_relevance") or None) != (b.get("system_relevance") or None):
            diffs.append(f"rank {a['rank']} relevance label: JSON {a.get('system_relevance')!r} vs HTML {b.get('system_relevance')!r}")
        if b.get("system_explanation") and norm_title(a.get("system_explanation") or "").replace("somewhat relevant", "").strip() \
                != norm_title(b["system_explanation"]).strip():
            diffs.append(f"rank {a['rank']} explanation differs")
    if parsed["system"] == "asta":  # Labs trace lines are transient, not in the saved page
        html_trace = " \n".join(parsed["trace"])
        missing = [t for t in rec.get("trace", []) if norm_title(t) not in norm_title(html_trace)]
        if missing:
            diffs.append(f"trace lines in JSON but not in HTML: {missing[:3]}")
    if parsed.get("system_messages") or parsed["system"] == "scholar_labs":
        a = norm_title(" ".join(_keep(parsed["system_messages"])))
        b = norm_title(" ".join(_keep(rec.get("system_messages", []))))
        if a != b:
            diffs.append(f"system_messages differ: JSON {b[:90]!r} vs HTML {a[:90]!r}")
    if parsed.get("query") and rec.get("condition") != "asta_diligent" and norm_title(parsed["query"]) != norm_title(rec.get("query_text", "")):
        diffs.append(f"query typed differs: page shows {parsed['query']!r}")
    rs, lat = parsed.get("researched_s"), rec.get("latency_s")
    if rs is not None and isinstance(lat, (int, float)) and lat + 3 < rs:
        diffs.append(f"latency_s {lat} is SHORTER than the page's own 'Researched for {rs} s'")
    return diffs


def export(files: list[Path]) -> None:
    """Write the parser's full output to runs/parsed/<run_id>.json (never touches the operator's run files)."""
    out_dir = RUNS / "parsed"
    out_dir.mkdir(exist_ok=True)
    for f in files:
        rec = json.loads(f.read_text())
        html = RUNS.parent / (rec.get("raw_capture") or [""])[0]
        if html.is_file():
            (out_dir / f.name).write_text(json.dumps(parse(html, rec.get("condition", "")), indent=1, ensure_ascii=False))
    print(f"exported {len(list(out_dir.glob('*.json')))} files to {out_dir}")


def main() -> int:
    cmd, ids = (sys.argv[1] if len(sys.argv) > 1 else "check"), sys.argv[2:]
    files = sorted(RUNS.glob("*.json"))
    files = [f for f in files if f.name != "session.json" and (not ids or f.stem in ids)]
    bad = 0
    if cmd == "export":
        export(files)
        return 0
    for f in files:
        rec = json.loads(f.read_text())
        if str(rec.get("condition", "")).startswith("pf_"):  # PROTOCOL D14: automatic agent runs have no page capture
            if cmd == "check":
                print(f"SKIP {rec['run_id']}: automatic run (D14), no HTML")
            continue
        html = RUNS.parent / (rec.get("raw_capture") or [""])[0]
        if cmd == "export":
            continue
        if cmd == "show":
            print(json.dumps(parse(html, rec.get('condition', '')), indent=1, ensure_ascii=False)[:6000])
            continue
        errs = check_record(rec)
        parsed = parse(html, rec.get('condition', '')) if html.is_file() else None
        diffs = compare(rec, parsed) if parsed else ["no HTML to compare"]
        warns = parsed["warnings"] if parsed else []
        if rec.get("more_results_exhausted"):  # PROTOCOL D11: the button did not add papers
            warns = [w for w in warns if "'More results' button is visible" not in w]
        is_pilot = rec["run_id"].startswith("PILOT-")
        if not is_pilot and rec.get("condition") == "scholar_labs" and "more_results_clicks" not in rec:
            errs.append("scholar_labs run without more_results_clicks (PROTOCOL D11)")
        if not is_pilot and "system_reported_s" not in rec:
            errs.append("missing system_reported_s (PROTOCOL D12)")
        status = "OK" if not (errs or diffs) else "DIFF"
        bad += status != "OK"
        print(f"{status:4} {rec['run_id']}: {len(rec.get('results', []))} results"
              + "".join(f"\n       schema: {e}" for e in errs) + "".join(f"\n       diff: {d}" for d in diffs)
              + "".join(f"\n       warn: {w}" for w in warns))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
