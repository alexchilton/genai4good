"""Output-hygiene metrics for code-agent runs, on the IDs common to all given runs (light: reads rec JSONs only).
usage: python -I scripts/hygiene.py --split Test runs/A runs/B [...]
blank = empty answer; placeholder = evidence missing or containing '(no locator)'; loc==claim = 3-field lines whose
locator equals the claim; unbacked = answer states a non-trivial number not printed by code / given in the question."""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))
from g4g.contract import unbacked  # noqa: E402
from g4g.packs import questions  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--split", default="Test")
ap.add_argument("runs", nargs="+")
a = ap.parse_args()
qs = {q["ID"]: q for q in questions(a.split)}
recs = {}
for r in a.runs:
    recs[r] = {json.loads(p.read_text())["id"]: json.loads(p.read_text()) for p in (Path(r) / "rec").glob("*.json")}
common = set.intersection(*(set(v) for v in recs.values())) & set(qs)
print(f"common ids: {len(common)}")
print(f"{'run':40s} {'blank':>6s} {'placeh':>7s} {'loc=cl':>7s} {'lines':>6s} {'unback':>7s} {'calls':>6s} {'gen':>6s}")
for r, rs in recs.items():
    blank = ph = lc = nl = ub = 0
    calls = gen = 0
    for i in common:
        x = rs[i]
        ans = (x.get("answer") or "").strip()
        ev = x.get("evidence") or []
        blank += not ans
        ph += (not ev) or any("no locator" in e for e in ev)
        for e in ev:
            parts = [p.strip() for p in e.lstrip("- ").split("|")]
            nl += 1
            lc += len(parts) >= 3 and parts[1].strip('" ') == parts[2].strip('" ')
        ub += bool(ans) and bool(unbacked(ans, x, qs[i]))
        calls += x.get("calls", 0)
        gen += x.get("gen_tokens", 0)
    n = len(common) or 1
    print(f"{r:40s} {blank:6d} {ph:7d} {lc:7d} {nl:6d} {ub:7d} {calls / n:6.1f} {gen / n:6.0f}")
