#!/usr/bin/env bash
# report.md -> report.html -> report.pdf (pandoc + headless Chrome; mermaid rendered in the browser).
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p vendor
[ -f vendor/mermaid.min.js ] || curl -sSfL -o vendor/mermaid.min.js https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js
pandoc -f markdown+lists_without_preceding_blankline report.md -s --metadata pagetitle="paperfinder report" --css style.css \
  --include-after-body=<(printf '<script src="vendor/mermaid.min.js"></script><script>%s</script>' \
    'document.querySelectorAll("pre.mermaid").forEach(p=>{p.textContent=p.innerText});mermaid.initialize({startOnLoad:true,theme:"neutral",flowchart:{useMaxWidth:true}});') \
  -o report.html
CHROME=${CHROME:-$(command -v google-chrome || command -v chromium)}
"$CHROME" --headless=new --disable-gpu --no-sandbox --allow-file-access-from-files --virtual-time-budget=15000 \
  --no-pdf-header-footer --print-to-pdf=report.pdf "file://$PWD/report.html" 2>/dev/null
echo "report.pdf: $(pdfinfo report.pdf | awk '/^Pages/{print $2}') pages"
