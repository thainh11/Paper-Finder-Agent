#!/usr/bin/env bash
# Build the submission folder dist/findpaper-submission/ (no zip).
# Whitelist copy, then a privacy/secret scan of every file in the package; any hit aborts.
# Not shipped:
#   .env;
#   part1/runs (raw, with personal data; only the scrubbed copy part1/release/runs);
#   every cache: part1/cache (PDFs, full texts, lookups), part2/cache (2.1 GB API/LLM response cache), part2/eval/cache;
#   the demo video report/demo.mp4 (submitted separately);
#   virtualenvs; internal planning docs; the cloned asta-paper-finder.
set -euo pipefail
cd "$(dirname "$0")"
OUT=dist/findpaper-submission
rm -rf dist && mkdir -p "$OUT"
EX=(--exclude __pycache__ --exclude '*.pyc' --exclude .venv --exclude '.env')

python part1/scripts/scrub.py >/dev/null   # refresh part1/release from part1/runs; exits non-zero on any residual PII

cp README.md "$OUT/"
mkdir -p "$OUT/report"
cp report/report.md report/report.pdf report/fig_abstain.webp report/style.css report/build_pdf.sh report/video_script.md "$OUT/report/"
mkdir -p "$OUT/report/video"
cp report/video/{narrate,render_slides,record_ui,cut_clips,assemble}.py "$OUT/report/video/"

mkdir -p "$OUT/part1"
rsync -a "${EX[@]}" part1/PROTOCOL.md part1/RUNLIST.md part1/requirements.txt part1/scripts part1/data part1/prompts \
  part1/templates part1/judging part1/analysis part1/release "$OUT/part1/"

mkdir -p "$OUT/part2"
rsync -a "${EX[@]}" --exclude /eval/cache part2/README.md part2/requirements.txt part2/paperfinder part2/eval part2/design-system "$OUT/part2/"

# ---- privacy / secret scan over the whole package
python3 - "$OUT" <<'EOF'
import os, re, sys
from pathlib import Path
root = Path(sys.argv[1])
env = {}
for line in Path(".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
terms = [t for t in env.get("PII_TERMS", "").split("|") if t.strip()]
needles = [t.lower() for t in terms] + [env.get("OPENALEX_API_KEY", "").lower()]
needles = [n for n in needles if len(n) >= 4]
email = re.compile(rb"[A-Za-z0-9._%+-]+@(gmail|googlemail|yahoo|outlook|hotmail)\.[A-Za-z]{2,}", re.I)
hits = []
for p in root.rglob("*"):
    if not p.is_file():
        continue
    data = p.read_bytes()
    low = data.lower()
    hits += [f"{p}: secret/PII term #{i}" for i, n in enumerate(needles) if n.encode() in low]
    # author contact e-mails inside paper passages (part1/judging) are public paper text, not operator PII
    if email.search(data) and "judging" not in p.parts:
        hits.append(f"{p}: personal e-mail address")
if hits:
    print("\n".join(hits[:50]))
    sys.exit("privacy scan FAILED")
print(f"privacy scan: {sum(1 for p in root.rglob('*') if p.is_file())} files, 0 hits")
EOF

du -sh "$OUT"
