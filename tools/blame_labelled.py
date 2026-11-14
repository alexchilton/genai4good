"""Where does each miss come from? For every labelled Test row and every expected element:
  OK        the element is in the answer
  WRITER    not in the answer, but in the fact list the writer saw  -> prompt or model
  PIPELINE  not in the fact list either                              -> retrieval / operations / facts
    python3 tools/blame_labelled.py scratch/full600_branch.jsonl [labels.jsonl ...]
Labels default: dev/test_expected*.jsonl + dev/labels/part_*.jsonl. Per-row classes go to scratch/blame_<run>.jsonl.
found() is src/run_answers.py's rule (numbers at the expected decimals, strings as whole words).
"""
import collections, glob, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "src/run_answers.py").read_text(); exec("import re\n" + src[src.index("def found("):src.index("m = catalog.manifest()")])
run = sys.argv[1]; labs = sys.argv[2:] or sorted(glob.glob(str(ROOT / "dev/test_expected*.jsonl"))) + sorted(glob.glob(str(ROOT / "dev/labels/part_*.jsonl")))
R = {}
for l in open(run):
    d = json.loads(l); tr = d.get("trace") or []
    facts = "\n".join(t for t in tr if isinstance(t, str) and t.lstrip().startswith("facts:"))
    R[d["ID"]] = (d["answer"], facts)
L = {}
for f in labs:
    for l in open(f):
        r = json.loads(l)
        if r.get("expected"): L[r["ID"]] = r
el = collections.Counter(); row = collections.Counter(); dom = collections.defaultdict(collections.Counter); out = []
for i, r in L.items():
    if i not in R: continue
    ans, facts = R[i]; cls = []
    for e in r["expected"]:
        c = "OK" if found(e, ans) else ("WRITER" if found(e, facts) else "PIPELINE"); cls.append(c); el[c] += 1
    rc = "OK" if all(c == "OK" for c in cls) else ("PIPELINE" if "PIPELINE" in cls else "WRITER")
    row[rc] += 1; dom[r["Domain"]][rc] += 1; out.append({"ID": i, "Domain": r["Domain"], "row": rc, "elements": cls, "confidence": r.get("confidence", "high")})
name = Path(run).stem; (ROOT / f"scratch/blame_{name}.jsonl").write_text("".join(json.dumps(o) + "\n" for o in out))
n = sum(row.values()); print(f"{run}: {n} labelled rows | rows OK {row['OK']} ({row['OK']/n:.1%}), WRITER {row['WRITER']} ({row['WRITER']/n:.1%}), PIPELINE {row['PIPELINE']} ({row['PIPELINE']/n:.1%})")
print(f"  elements: OK {el['OK']}, WRITER {el['WRITER']}, PIPELINE {el['PIPELINE']}")
for d, c in sorted(dom.items()): print(f"  {d}: OK {c['OK']}, WRITER {c['WRITER']}, PIPELINE {c['PIPELINE']}")
