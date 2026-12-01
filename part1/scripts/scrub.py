"""Write a de-identified copy of runs/ for submission. The originals are never modified.

  python scripts/scrub.py [--out release]       -> release/runs/{*.json, raw/*.html, parsed/*.json}

Removed or pseudonymized (see PRIVACY below), then VERIFIED: the script re-scans its own output for every
sensitive pattern and term, checks that the originals are byte-identical to before, and that the parser
extracts exactly the same results from each scrubbed page as from the original. Any failure exits non-zero.

PRIVACY
  * e-mail addresses                       -> user@example.invalid
  * account holder terms (PII_TERMS)       -> fixed placeholders, in HTML and JSON
  * Google profile-photo URLs              -> //example.invalid/avatar.jpg   (Scholar cache links are kept)
  * IPv4 addresses                         -> 0.0.0.0
  * session.json: ip, region, org          -> "<redacted>"  (country, browser, UI language are kept)
  * Asta thread UUIDs and Scholar Labs session ids -> stable pseudonyms (same id -> same pseudonym), so runs of
    one thread can still be linked, but the original share/session links no longer work.
PII_TERMS comes from the environment or findpaper/.env: terms separated by '|' (e.g. the account holder's name
and e-mail handle). It is deliberately not stored in part1/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from common import ROOT, RUNS

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHOTO = re.compile(r"(?:https?:)?//[A-Za-z0-9.\-]*googleusercontent\.com/(?!scholar)[^\s\"'<>)]+")
IPV4 = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
ASTA_THREAD = re.compile(r"asta\.allen\.ai/chat/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
LABS_SESSION = re.compile(r"scholar_labs/search/session/(\d{10,})")
SESSION_REDACT = ("ip", "region", "org")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pseudonym(kind: str, original: str) -> str:
    h = hashlib.sha256(f"{kind}:{original}".encode()).hexdigest()
    return f"00000000-0000-4000-8000-{h[:12]}" if kind == "uuid" else str(int(h[:15], 16))[:len(original)].rjust(len(original), "9")


class Scrubber:
    def __init__(self, terms: list[str], files: list[Path]):
        self.terms = sorted({t for t in terms if t}, key=len, reverse=True)
        texts = [f.read_text(errors="ignore") for f in files]
        self.uuids = sorted({m for t in texts for m in ASTA_THREAD.findall(t)})
        self.sessions = sorted({m for t in texts for m in LABS_SESSION.findall(t)})

    def text(self, s: str) -> str:
        s = PHOTO.sub("//example.invalid/avatar.jpg", s)
        s = EMAIL.sub("user@example.invalid", s)
        for t in self.terms:
            s = re.sub(re.escape(t), "ACCOUNT-HOLDER" if " " in t else "account-handle", s, flags=re.I)
        s = IPV4.sub("0.0.0.0", s)
        for u in self.uuids:
            s = s.replace(u, pseudonym("uuid", u))
        for n in self.sessions:
            s = s.replace(n, pseudonym("num", n))
        return s


def scan(s: str, terms: list[str], uuids: list[str], sessions: list[str]) -> list[str]:
    left = [f"email {m}" for m in EMAIL.findall(s) if not m.endswith("@example.invalid")]
    left += [f"photo {m[:50]}" for m in PHOTO.findall(s) if "example.invalid" not in m]
    left += [f"ip {m}" for m in IPV4.findall(s) if m != "0.0.0.0"]
    left += [f"term {t!r}" for t in terms if re.search(re.escape(t), s, re.I)]
    left += [f"thread {u}" for u in uuids if u in s]
    left += [f"labs session {n}" for n in sessions if n in s]
    return left


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="release")
    args = ap.parse_args()
    terms = [t.strip() for t in os.environ.get("PII_TERMS", "").split("|") if t.strip()]
    if not terms:
        print("WARNING: PII_TERMS is empty; only e-mail, IP, photo URL and session ids are scrubbed")
    out_root = ROOT / args.out
    out_runs = out_root / "runs"
    srcs = [p for p in sorted(RUNS.rglob("*")) if p.is_file() and "parsed" not in p.parts]
    before = {p: sha(p) for p in srcs}
    sc = Scrubber(terms, srcs)
    if out_runs.exists():
        shutil.rmtree(out_runs)
    for p in srcs:
        dst = out_runs / p.relative_to(RUNS)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if p.name == "session.json":
            d = json.loads(p.read_text())
            for k in SESSION_REDACT:
                if k in d:
                    d[k] = "<redacted>"
            dst.write_text(sc.text(json.dumps(d, indent=2, ensure_ascii=False)))
        else:
            dst.write_text(sc.text(p.read_text(errors="ignore")))

    # ---- verification
    problems = []
    if any(sha(p) != h for p, h in before.items()):
        problems.append("ORIGINAL FILES CHANGED")
    for q in sorted(out_runs.rglob("*")):
        if q.is_file():
            for hit in scan(q.read_text(errors="ignore"), terms, sc.uuids, sc.sessions):
                problems.append(f"{q.relative_to(out_root)}: still contains {hit}")
            if q.suffix == ".json":
                json.loads(q.read_text())  # must stay valid JSON
    if problems:
        print("\n".join(problems[:40]))
        return 1

    env = {**os.environ, "PART1_ROOT": str(out_root)}
    py = [sys.executable, str(Path(__file__).parent / "parse_html.py")]
    subprocess.run([*py, "export"], env=env, check=True, capture_output=True)
    from parse_html import parse
    same = diff = 0
    for rec_path in sorted(RUNS.glob("*.json")):
        if rec_path.name == "session.json":
            continue
        rec = json.loads(rec_path.read_text())
        rel = (rec.get("raw_capture") or [""])[0]
        orig, new = ROOT / rel, out_root / rel
        if not (orig.is_file() and new.is_file()):
            continue
        a = sc.text(json.dumps(parse(orig, rec["condition"]), sort_keys=True, ensure_ascii=False))
        b = json.dumps(parse(new, rec["condition"]), sort_keys=True, ensure_ascii=False)
        if a == b:
            same += 1
        else:
            diff += 1
            print(f"PARSE MISMATCH after scrubbing: {rec_path.name}")
    chk = subprocess.run([*py, "check"], env=env, capture_output=True, text=True)
    bad = [l for l in chk.stdout.splitlines() if l.startswith("DIFF")]
    print(f"scrubbed {len(srcs)} files -> {out_runs}")
    print(f"originals unchanged: yes | residual PII hits: 0 | parser output identical on {same} runs, {diff} differ | "
          f"parse check DIFF lines: {len(bad)}")
    if bad:
        print("\n".join(bad))
    for p in out_runs.rglob("session.json"):
        print("session.json ->", {k: v for k, v in json.loads(p.read_text()).items() if k in ("ip", "country", "region", "org", "browser")})
    return 1 if diff or bad else 0


if __name__ == "__main__":
    sys.exit(main())
