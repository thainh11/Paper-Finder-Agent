"""Freeze rubrics: data/rubrics_draft.json + data/rubric_overrides.json -> data/rubrics.json.

The draft is produced by prompting an LLM with prompts/rubric.md and the query text only.
Overrides record every manual change with a reason. The frozen file carries a sha256 and a
timestamp; the protocol requires freezing before any system run, so the hash can be quoted
in the report as evidence that rubrics did not change after outputs were seen.

Usage: python scripts/freeze_rubrics.py
"""
from __future__ import annotations

import copy
import hashlib
import json
import time
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def main() -> None:
    draft = json.loads((DATA / "rubrics_draft.json").read_text())
    overrides = {k: v for k, v in json.loads((DATA / "rubric_overrides.json").read_text()).items()
                 if not k.startswith("_")}
    unknown = set(overrides) - set(draft)
    if unknown:
        raise SystemExit(f"overrides for unknown qids: {sorted(unknown)}")

    frozen = copy.deepcopy(draft)
    for qid, ov in overrides.items():
        r = frozen[qid]
        for key in ("gs_query", "year_from", "year_to"):
            if key in ov:
                r[key] = ov[key]
        by_id = {c["id"]: c for c in r["criteria"]}
        for cid, patch in ov.get("criteria_patch", {}).items():
            if cid not in by_id:
                raise SystemExit(f"{qid}: no criterion {cid}")
            by_id[cid].update(patch)
        r["criteria"] += ov.get("criteria_add", [])
        r["review"] = ov["reason"]

    body = json.dumps(frozen, indent=1, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(body.encode()).hexdigest()
    (DATA / "rubrics.json").write_text(body)
    (DATA / "rubrics.lock").write_text(json.dumps(
        {"sha256": digest, "frozen_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
         "n_queries": len(frozen), "n_overridden": len(overrides)}, indent=1))
    n_inj = sum(c.get("injected", False) for r in frozen.values() for c in r["criteria"])
    print(f"froze {len(frozen)} rubrics ({len(overrides)} overridden, {n_inj} injected criteria) sha256={digest[:16]}")


if __name__ == "__main__":
    main()
