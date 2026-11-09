"""LLM-free scorer for code-labelled splits (cg*): share of label numbers (those not given in the question) that the
answer states, matched at the label's own precision (also accepts the label as a percent/fraction twin).
usage: numscore.py <run> <split> [judge file to correlate with]   -> per family mean + overall, and r vs the J1 judge."""
import json, re, sys
from collections import defaultdict
from pathlib import Path
run, split = Path(sys.argv[1]), sys.argv[2]
NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
def nums(s):
    out = []
    for x in NUM.findall(s):
        t = x.replace(",", "")
        try: out.append((float(t), len(t.split(".")[1]) if "." in t else 0))
        except ValueError: pass
    return out
def score(q, ans):
    qn = {v for v, _ in nums(q["Question"])}
    lab = [(v, d) for v, d in nums(q["Answer"]) if v not in qn]
    if not lab: return None
    got = [v for v, _ in nums(ans)]
    ok = sum(any(abs(g - v) <= 0.5 * 10 ** -d + 1e-9 or abs(g - v * 100) <= 0.5 * 10 ** -d for g in got) for v, d in lab)
    return ok / len(lab)
Q = {json.loads(l)["ID"]: json.loads(l) for l in open(split, encoding="utf-8")}
J = {}
if len(sys.argv) > 3 and (run / sys.argv[3]).exists():
    J = {json.loads(l)["id"]: json.loads(l).get("score") for l in open(run / sys.argv[3], encoding="utf-8")}
fam, pairs = defaultdict(list), []
for p in (run / "rec").glob("*.json"):
    r = json.loads(p.read_text(encoding="utf-8")); q = Q.get(r["id"])
    if not q: continue
    s = score(q, r.get("answer") or "")
    if s is None: continue
    fam[q.get("family", "?")].append(s)
    if J.get(r["id"]) is not None: pairs.append((s, J[r["id"]]))
allv = [x for v in fam.values() for x in v]
for f, v in sorted(fam.items()): print(f"  {f:18s} n={len(v):3d} num={sum(v)/len(v):.3f}")
print(f"overall n={len(allv)} num={sum(allv)/max(1,len(allv)):.3f}", end="")
if len(pairs) > 5:
    import statistics as st
    a, b = zip(*pairs); print(f"  | r vs J1 = {st.correlation(a, b):.3f} (n={len(pairs)}), J1 mean {st.mean(b):.3f}")
else: print()
