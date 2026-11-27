"""Where does each miss come from? For every labelled Test row and every expected element:
  OK        the element is in the answer
  WRITER    in the fact list, never in any model draft                -> prompt or model
  DROPPED   in a model draft, removed by Python's checks (prune/bound) -> pipeline post-processing
  PIPELINE  not in the fact list either                              -> retrieval / operations / facts
    python3 tools/blame_labelled.py scratch/full600_branch.jsonl [labels.jsonl ...]
Labels default: dev/test_expected*.jsonl + dev/labels/part_*.jsonl. Per-row classes go to scratch/blame_<run>.jsonl.
found() is src/run_answers.py's rule (numbers at the expected decimals, strings as whole words).
"""
import collections, glob, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools")); from match import found2 as found      # format-tolerant, same for every file
run = sys.argv[1]; labs = sys.argv[2:] or [str(ROOT / "dev/labels/all.jsonl")]
R = {}
for l in open(run):
    d = json.loads(l); tr = d.get("trace") or []
    facts = "\n".join(t for t in tr if isinstance(t, str) and t.lstrip().startswith("facts:"))
    drafts = "\n".join(t for t in tr if isinstance(t, str) and re.match(r"\s*(write|sampled draft|rewrite|write \(no-value\))", t))
    R[d["ID"]] = (d["answer"], facts, drafts)
L = {}
for f in labs:
    for l in open(f):
        r = json.loads(l)
        if r.get("expected"): L[r["ID"]] = r
el = collections.Counter(); row = collections.Counter(); dom = collections.defaultdict(collections.Counter); out = []
for i, r in L.items():
    if i not in R: continue
    ans, facts, drafts = R[i]; cls = []
    for e in r["expected"]:
        c = "OK" if found(e, ans) else ("PIPELINE" if not found(e, facts) else ("DROPPED" if found(e, drafts) else "WRITER"))
        cls.append(c); el[c] += 1
    rc = "OK" if all(c == "OK" for c in cls) else next(k for k in ("PIPELINE", "WRITER", "DROPPED") if k in cls)
    row[rc] += 1; dom[r["Domain"]][rc] += 1; out.append({"ID": i, "Domain": r["Domain"], "row": rc, "elements": cls, "confidence": r.get("confidence", "high")})
name = Path(run).stem; (ROOT / f"scratch/blame_{name}.jsonl").write_text("".join(json.dumps(o) + "\n" for o in out))
n = sum(row.values()); K = ("OK", "PIPELINE", "WRITER", "DROPPED")
print(f"{run}: {n} labelled rows | " + ", ".join(f"{k} {row[k]} ({row[k]/n:.1%})" for k in K))
print("  elements: " + ", ".join(f"{k} {el[k]}" for k in K))
for d, c in sorted(dom.items()): print(f"  {d}: " + ", ".join(f"{k} {c[k]}" for k in K))
